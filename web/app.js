import { live, setText, startText, t } from './i18n.js';
import text from './text-case.js';
import { showIdentity, showSignIn } from './shell.js';
import { $, button, date, el, error, getState, icon, modeOptions, onShortcut, options, reason, renderGaps, request, setState, toast } from './ui.js';
import { initChanges, lockChanges, readChanges, resetChanges } from './changes.js';
import { openPicker, operationLabel } from './picker.js';
import { openScope } from './scope.js';
import { openSettings } from './settings.js';
import { currentRequest, restoreLocation, submitReport } from './report.js';

startText(text);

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
  if (!$('report').hidden) setState('stale');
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
  setText($('run').querySelector('span'), () => t(submitting ? 'case.running' : 'case.run'));
}

// Synthetic values. They are sent as written and stay the same in both languages.
const demoAmount = { direction: 'output', field: 'ORDER.AMOUNT', before: '未稅金額', after: '含稅金額', sample: true };

function selectOperation(op, reset = false, changes) {
  const keep = !reset && sameOperation(selected, op);
  selected = op;
  $('selected').replaceChildren(op ? operationLabel(op) : live(() => t('case.noOperation')));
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
    [sap, 'chart', 'tax', [demoAmount]],
    [sap, 'route', 'currency', [demoAmount, currency]],
    [orders, 'code', 'discount', [{ kind: 'add', direction: 'output', field: 'discountReason' }]]
  ];
  const buttons = cases.filter(([op]) => op).map(([op, image, name, changes]) => {
    const label = () => t('example.' + name);
    const content = el('span', '', el('strong', '', label), el('span', 'hint', () => t('example.' + name + '.note')));
    const apply = button('example', content, () => {
      selectOperation(op, true, changes);
      $('run').focus();
      toast(() => t('example.applied', { name: label() }));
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
    const { at, versions } = scope;
    setText($('scope-summary'), () => [
      at && date(at), versions && t('common.pinned', { n: Object.keys(versions).length })
    ].filter(Boolean).join(' · '));
    modeOptions($('mode'), data.modes, mode);
    renderGaps($('catalog-gaps'), data.gaps);
    const ops = upstream(data);
    renderExamples(ops);
    $('explore').href = '/explore.html?' + scopeParams(scope);
    const match = ops.find(op => sameOperation(op, wanted || (reset ? null : selected)));
    selectOperation(match || ops[0], reset, match && wanted?.changes);
    if (wanted && !match) error('case-error', () => t('case.notInScope'));
    return !wanted || !!match;
  } catch (err) {
    if (epoch !== catalogEpoch) return false;
    if (!catalog && err.status === 401) showSignIn();
    if (catalog) $('environment').value = catalog.environment;
    else setText($('selected'), () => t('case.loadFailed'));
    error('catalog-error', reason(err), () => loadCatalog(next, reset, wanted));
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
  const state = getState();
  if (!await loadCatalog({ environment, at, versions }, true, { id: operation, version, changes })) return;
  setState(state);
  showCase();
  toast(() => t('case.reused'));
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
