'use strict';

const $ = id => document.getElementById(id);
const directions = { input: '輸入', output: '輸出', changing: '雙向', tables: '表格' };
const kinds = {
  semantic_change: '語意變更', add: '新增欄位', remove: '移除欄位',
  type_change: '型別變更', add_enum_value: '新增列舉值', retire: '操作下架'
};
const modes = { off: '停用', llm: '直連 LLM', a2a: '外部 Agent · A2A', corgi: 'Corgi Agent' };
const statuses = { affected: '有影響', unknown: '待確認', excluded: '已排除' };
const aiStates = {
  off: '已停用', queued: '排隊中', running: '判讀中', ready: '判讀完成',
  failed: '判讀失敗', uncertain: '受理狀態不明', canceled: '已取消', invalid: '結果無效',
  restricted: '授權或設定已變更', no_evidence: '缺少可引用證據', rejected: 'Agent 已拒絕'
};
let catalog, selected, scope = {}, changeId = 0, submitting = false;
let currentReport, pollTimer, reportEpoch = 0;
let catalogEpoch = 0, searchTimer, searchEpoch = 0, matches = [];
let toastTimer;

function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children.filter(item => item != null));
  return node;
}

function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '#i-' + name);
  svg.append(use);
  return svg;
}

function button(cls, label, action) {
  const b = el('button', cls, label);
  b.type = 'button';
  b.addEventListener('click', action);
  return b;
}

function options(select, entries, value) {
  select.replaceChildren(...Object.entries(entries).map(([key, label]) => new Option(label, key)));
  if (Object.hasOwn(entries, value)) select.value = value;
}

function error(id, message, retry) {
  const box = $(id);
  box.hidden = !message;
  box.replaceChildren(message || '');
  if (retry) box.append(button('link', '重試', retry));
}

function toast(message) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 3200);
}

function date(value) {
  return value ? new Date(value).toLocaleString('zh-TW', { hour12: false }) : '目前部署';
}

async function api(path, body, method = body ? 'POST' : 'GET') {
  const response = await fetch('/api/' + path, {
    method, cache: 'no-store', mode: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined
  });
  const data = response.status === 204 ? {} : await response.json().catch(() => null);
  if (!response.ok || !data || data.error) {
    const failure = new Error(data?.error || '無法取得有效回應（HTTP ' + response.status + '）');
    failure.status = response.status;
    throw failure;
  }
  return data;
}

for (const b of document.querySelectorAll('.close')) {
  b.onclick = () => b.closest('dialog').close();
}

function renderGaps(container, gaps) {
  container.replaceChildren();
  if (!gaps?.length) return;
  const details = el('details', 'gaps',
    el('summary', '', icon('warn'), '資料缺口 · ' + gaps.length),
    el('ul', '', ...gaps.map(g => el('li', '', g))));
  container.append(details);
}

function modeOptions(select, enabled, value) {
  const entries = { off: modes.off };
  for (const key of enabled || []) {
    if (Object.hasOwn(modes, key)) entries[key] = modes[key];
  }
  options(select, entries, value);
}

function getCatalog(settings, query = '') {
  const params = new URLSearchParams();
  for (const key of ['environment', 'at', 'versions']) {
    if (settings[key]) params.set(key, key === 'versions' ? JSON.stringify(settings[key]) : settings[key]);
  }
  if (query) params.set('query', query);
  const search = params.toString();
  return api(search ? 'catalog?' + search : 'catalog');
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

function controls(loading = false) {
  const locked = submitting || loading;
  for (const id of ['scope-open', 'find', 'operation', 'reset', 'environment', 'admin']) {
    $(id).disabled = locked || !catalog;
  }
  $('run').disabled = $('add').disabled = locked || !selected;
  $('mode').disabled = locked;
  for (const fieldset of $('changes').children) fieldset.disabled = locked;
  $('run').querySelector('span').textContent = submitting ? '分析中…' : '開始分析';
}

function selectOperation(op, reset = false) {
  const keep = !reset && sameOperation(selected, op);
  selected = op;
  $('selected').replaceChildren(op ? operationLabel(op) : '找不到上游操作，請調整範圍');
  if (!keep) {
    $('changes').replaceChildren();
    if (op) {
      const initial = catalog.demo && op.protocol === 'sap' && op.module === 'SD' &&
        sameOperation(op, upstream(catalog)[0]);
      addChange(initial ? { before: '未稅金額', after: '含稅金額' } : {});
    }
    renumber();
  }
  error('case-error');
  controls();
}

async function loadCatalog(next = {}, reset = false) {
  const epoch = ++catalogEpoch;
  controls(true);
  error('catalog-error');
  try {
    const data = await getCatalog(next);
    if (epoch !== catalogEpoch) return;
    const mode = !catalog || reset ? data.defaultMode : $('mode').value;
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
    selectOperation((!reset && ops.find(op => sameOperation(op, selected))) || ops[0], reset);
  } catch (err) {
    if (epoch !== catalogEpoch) return;
    if (catalog) $('environment').value = catalog.environment;
    else $('selected').textContent = '目錄載入失敗';
    error('catalog-error', err.message, () => loadCatalog(next, reset));
    controls();
  }
}

$('environment').onchange = () => loadCatalog({ ...scope, environment: $('environment').value });
$('reset').onclick = () => loadCatalog({}, true);
$('scope-open').onclick = () => {
  const at = scope.at && new Date(scope.at);
  $('at').value = at ? new Date(at - at.getTimezoneOffset() * 60000).toISOString().slice(0, 19) : '';
  $('versions').value = scope.versions ? JSON.stringify(scope.versions, null, 2) : '';
  error('scope-error');
  $('scope').showModal();
};
$('latest').onclick = () => {
  $('at').value = $('versions').value = '';
  error('scope-error');
};
$('scope-form').onsubmit = event => {
  event.preventDefault();
  const next = { environment: scope.environment };
  if ($('at').value) next.at = new Date($('at').value).toISOString();
  if ($('versions').value.trim()) {
    try {
      const v = JSON.parse($('versions').value);
      if (!v || typeof v !== 'object' || Array.isArray(v) ||
          Object.entries(v).some(([service, list]) => !service.trim() || !Array.isArray(list) ||
            !list.length || list.some(s => typeof s !== 'string' || !s.trim()))) {
        throw new Error();
      }
      if (Object.keys(v).length) next.versions = v;
    } catch {
      error('scope-error', '請填入有效的 JSON 物件，每個服務至少需有一個版本字串。');
      return;
    }
  }
  $('scope').close();
  loadCatalog(next);
};

function showMatches() {
  const mod = $('module');
  mod.disabled = $('protocol').value === 'http';
  const list = matches.filter(op =>
    (!$('protocol').value || op.protocol === $('protocol').value) &&
    (mod.disabled || !mod.value || (op.protocol === 'sap' && op.module === mod.value)));
  $('matches').textContent = list.length ? list.length + ' 項操作 · 切換操作會重設變更內容' : '沒有符合的上游操作';
  $('results').replaceChildren(...list.map(op => {
    const b = button('result', operationLabel(op), () => {
      selectOperation(op);
      $('picker').close();
    });
    b.setAttribute('aria-pressed', !!sameOperation(op, selected));
    return b;
  }));
}

$('find').onclick = $('operation').onclick = () => {
  $('query').value = $('protocol').value = '';
  matches = upstream(catalog);
  const modules = new Set(matches.filter(op => op.protocol === 'sap' && op.module).map(op => op.module));
  options($('module'), Object.fromEntries([['', '所有 SAP 模組'], ...[...modules].map(m => [m, m])]), '');
  showMatches();
  $('picker').showModal();
};
$('protocol').onchange = $('module').onchange = showMatches;
$('picker').onclose = () => { clearTimeout(searchTimer); searchEpoch++; };
$('query').oninput = () => {
  const epoch = ++searchEpoch;
  clearTimeout(searchTimer);
  matches = [];
  $('results').replaceChildren();
  $('matches').textContent = '搜尋中…';
  searchTimer = setTimeout(async () => {
    try {
      const query = $('query').value.trim();
      const data = query ? await getCatalog({ ...scope, at: catalog.at }, query) : catalog;
      if (epoch !== searchEpoch) return;
      matches = upstream(data);
      showMatches();
    } catch (err) {
      if (epoch === searchEpoch) $('matches').textContent = err.message;
    }
  }, 250);
};

function renumber() {
  const rows = [...$('changes').children];
  $('change-count').textContent = rows.length;
  rows.forEach((row, i) => {
    row.querySelector('.number').textContent = '變更 ' + String(i + 1).padStart(2, '0');
    row.querySelector('.remove').hidden = rows.length === 1;
  });
}

function chooseField(fields, direction, field, onPick) {
  const query = $('field-query');
  query.value = '';
  query.oninput = () => {
    const term = query.value.toLowerCase().trim();
    const filtered = fields.filter(f => [f.path, f.type, directions[f.direction]]
      .join(' ').toLowerCase().includes(term));
    const choices = filtered.map(f => {
      const label = el('span', 'op-label', el('strong', 'mono', f.path),
        el('span', 'hint', directions[f.direction], ' · ', f.direction, f.type && ' · ' + f.type));
      const b = button('result', label, () => {
        direction.value = f.direction;
        field.value = f.path;
        onPick();
        $('field-picker').close();
      });
      b.setAttribute('aria-pressed', direction.value === f.direction && field.value === f.path);
      return b;
    });
    $('field-results').replaceChildren(...(choices.length ? choices : ['找不到符合的契約欄位']));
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
  options(kind, kinds, 'semantic_change');
  options(direction, directions, first?.direction || 'output');
  field.value = first?.path || '';
  before.value = values.before || '';
  after.value = values.after || '';
  let hasDemoValues = !!values.before;
  before.oninput = after.oninput = () => { hasDemoValues = false; };
  function fieldType() {
    if (hasDemoValues && (kind.value !== 'semantic_change' || direction.value !== first?.direction || field.value !== first?.path)) {
      before.value = after.value = '';
      hasDemoValues = false;
    }
    const match = fields.find(f => f.direction === direction.value && f.path === field.value);
    row.querySelector('.type').textContent = match?.type || '';
    field.setCustomValidity(field.required && !field.value.trim() ? '請填寫欄位路徑' : '');
  }
  const suggestedPath = () => fields.find(f => f.direction === direction.value)?.path || '';
  direction.onchange = () => {
    if (kind.value !== 'add') field.value = suggestedPath();
    fieldType();
  };
  kind.onchange = () => {
    const retired = kind.value === 'retire';
    field.closest('.field-input').hidden = direction.closest('label').hidden = retired;
    field.required = !retired;
    if (kind.value === 'add' && fields.some(f => f.path === field.value)) field.value = '';
    if (kind.value !== 'add' && !field.value) field.value = suggestedPath();
    fieldType();
  };
  field.oninput = fieldType;
  row.querySelector('.remove').onclick = () => { row.remove(); renumber(); };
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

// The submitted snapshot stays independent of the editable case and the live catalog.
function snapshot(report) {
  const req = report.request;
  const changes = (req.changes || []).map((c, index) => {
    const label = [kinds[c.kind], directions[c.direction], c.field].filter(Boolean).join(' · ');
    const item = el('li', '', el('strong', '', '#' + (index + 1) + ' ' + label));
    if (c.before || c.after) item.append(el('div', 'preserve', (c.before || '—') + ' → ' + (c.after || '—')));
    if (c.example) item.append(el('div', 'hint preserve', '範例　' + c.example));
    return item;
  });
  const detail = el('details', 'snapshot',
    el('summary', '', el('b', 'mono', req.operation), el('span', 'tag', changes.length + ' 筆變更'),
      el('span', 'hint', req.environment, ' · ', date(report.created))),
    el('div', 'snapshot-info',
      el('div', '', '操作版本　', el('code', '', req.version)),
      el('div', '', '部署時間　', req.at ? date(req.at) : '建案時'),
      el('div', '', '報告編號　', el('code', '', report.id)),
      Object.keys(req.versions || {}).length ? el('div', '', '候選版本　', el('code', '', JSON.stringify(req.versions))) : null,
      el('ol', '', ...changes)));
  $('snapshot').replaceChildren(detail);
}

function renderStats(stats) {
  const labels = {
    services: ['服務', 'server'], apis: ['API', 'code'], features: ['前端功能', 'screen'],
    affected: ['有影響', 'affected'], unknown: ['待確認', 'unknown'], excluded: ['已排除', 'excluded']
  };
  $('stats').replaceChildren(...Object.entries(labels).map(([key, [label, image]]) =>
    el('div', key, el('span', '', icon(image), label), el('strong', '', stats[key] ?? 0))));
}

function sourceButton(id, full = false) {
  const source = evidenceById.get(id);
  if (!source) return el('span', 'hint', '證據無法取得 · ', id);
  const location = [source.file, source.line].filter(Boolean).join(':') || source.symbol || source.id;
  const link = button('source-link', full ? location : '證據 ' + id, () => {
    $('source').replaceChildren(
      el('div', 'eyebrow', '證據 ', id),
      el('strong', 'mono', location),
      el('div', 'hint mono', source.symbol),
      el('pre', '', el('code', '', source.excerpt || '此證據未提供程式碼節錄。')));
    $('evidence').showModal();
  });
  link.title = '查看證據 ' + id + ' · ' + location;
  link.setAttribute('aria-label', link.title);
  link.prepend(icon('code'));
  return link;
}

function renderAI(report) {
  const ai = report.ai || { status: 'off' };
  const waiting = ['queued', 'running'].includes(ai.status);
  const box = $('ai');
  const header = el('div', 'row', el('h2', '', icon('ai'), 'AI 判讀'),
    el('span', 'hint', report.request.mode === 'off' ? '' : modes[report.request.mode]),
    el('span', waiting ? 'tag loading' : 'tag', aiStates[ai.status] || '未知狀態'));
  box.replaceChildren(header);
  box.classList.toggle('inactive', ai.status === 'off');
  if (ai.status === 'off') return;
  if (waiting) {
    box.append(el('p', 'hint', '背景判讀中，結果將自動更新。可用報告連結稍後查看。'));
    return;
  }
  if (ai.explanation) box.append(el('p', 'preserve', ai.explanation));
  if (ai.status !== 'ready') {
    box.append(el('p', 'hint', '未取得有效判讀，以下路徑仍保留原始判定。'));
    return;
  }
  if (ai.verification?.length) {
    box.append(el('strong', '', '驗證建議'), el('ol', '', ...ai.verification.map(s => el('li', '', s))));
  }
  if (ai.evidenceIds?.length) {
    box.append(el('div', 'citations', ...ai.evidenceIds.map(id => sourceButton(id))));
  }
}

function hopRow(hop, index) {
  return el('li', 'hop', el('span', 'hop-number', index + 1),
    el('div', 'hop-content',
      el('div', 'hop-heading', el('strong', '', hop.service), el('code', '', hop.operation)),
      el('div', 'mono hint', hop.version),
      el('p', '', hop.field ? el('code', 'field', hop.field) : null, hop.use),
      hop.evidenceId ? sourceButton(hop.evidenceId, true) : el('span', 'hint', '此跳未附證據')));
}

function pathCard(path) {
  const status = Object.hasOwn(statuses, path.status) ? path.status : 'unknown';
  const hops = path.hops || [];
  const changes = (path.changes || []).map(i => {
    const change = currentReport.request.changes[i];
    return el('span', 'change-ref', '#' + (i + 1), ' ', change?.field || kinds[change?.kind]);
  });
  const route = el('span', 'route');
  hops.forEach((hop, i) => {
    if (i) route.append(el('span', 'arrow', hop.use === '上游變更' ? '＋' : '→'));
    route.append(el('span', '', hop.service || hop.operation));
  });
  if (!hops.length) route.append('未取得逐跳資料');
  const summary = el('summary', '',
    el('span', 'path-top', el('span', 'status ' + status, icon(status), statuses[status]),
      route, el('span', 'hint', hops.length + ' 跳')),
    el('span', 'reason', path.reason),
    changes.length ? el('span', 'change-refs', ...changes) : null,
    path.risk ? el('span', 'risk', icon('warn'), path.risk) : null);
  return el('details', 'panel path', summary, el('ol', 'hops', ...hops.map(hopRow)));
}

function updateExpand() {
  const paths = [...$('paths').children].filter(node => node.matches('details:not([hidden])'));
  const expanded = paths.every(node => node.open);
  $('expand').hidden = paths.length === 0;
  $('expand').setAttribute('aria-expanded', expanded);
  $('expand').textContent = expanded ? '全部收合' : '全部展開';
}

$('expand').onclick = () => {
  const open = $('expand').getAttribute('aria-expanded') !== 'true';
  for (const path of $('paths').querySelectorAll('details:not([hidden])')) path.open = open;
};

function renderPaths(paths) {
  const cards = paths.map(pathCard);
  const empty = el('p', 'panel empty', paths.length ? '沒有符合篩選條件的路徑。' : '此案沒有可列出的路徑。');
  $('paths').replaceChildren(...cards, empty);
  let pendingFrame;
  for (const card of cards) card.ontoggle = () => {
    if (pendingFrame) return;
    pendingFrame = requestAnimationFrame(() => {
      pendingFrame = null;
      updateExpand();
    });
  };
  const filters = { all: '全部', ...statuses };
  const buttons = Object.entries(filters).map(([key, label]) => {
    const count = key === 'all' ? paths.length : paths.filter(p => p.status === key).length;
    const b = button('filter', label, () => {
      for (const item of buttons) item.setAttribute('aria-pressed', item === b);
      cards.forEach((card, i) => { card.hidden = key !== 'all' && paths[i].status !== key; });
      empty.hidden = count !== 0;
      updateExpand();
    });
    b.append(el('span', '', count));
    return b;
  });
  $('filters').replaceChildren(...buttons);
  buttons[0].click();
  if (cards.length) cards[0].open = true;
}

function stopPolling() {
  clearTimeout(pollTimer);
  error('poll-error');
  return ++reportEpoch;
}

const evidenceById = new Map();

function schedulePoll(epoch, delay = 2500) {
  if (!['queued', 'running'].includes(currentReport?.ai?.status)) return;
  const id = currentReport.id;
  pollTimer = setTimeout(async () => {
    try {
      const data = await api('reports/' + encodeURIComponent(id));
      if (epoch !== reportEpoch) return;
      error('poll-error');
      // Updated access can change the visible subset of an otherwise fixed report.
      if (['paths', 'gaps', 'stats', 'evidence'].some(key =>
        JSON.stringify(currentReport[key]) !== JSON.stringify(data[key]))) {
        displayReport(data, epoch);
        return;
      }
      currentReport = data;
      renderAI(data);
      schedulePoll(epoch);
    } catch (err) {
      if (epoch !== reportEpoch) return;
      if ([401, 403, 404, 410].includes(err.status)) {
        unavailable(id, err.message);
        return;
      }
      error('poll-error', '暫時無法更新判讀，稍後會自動重試。' + err.message);
      schedulePoll(epoch, Math.min(30000, delay * 2));
    }
  }, delay);
}

function clearReport() {
  if ($('evidence').open) $('evidence').close();
  evidenceById.clear();
  currentReport = null;
  $('copy').hidden = $('report').hidden = true;
  for (const id of ['snapshot', 'stats', 'gaps', 'ai', 'paths', 'filters', 'source']) $(id).replaceChildren();
  error('report-error');
}

function unavailable(id, message) {
  clearReport();
  $('state').textContent = '讀取失敗';
  error('report-error', message, () => openReport(id));
}

function displayReport(data, epoch) {
  clearReport();
  currentReport = data;
  for (const item of data.evidence || []) evidenceById.set(item.id, item);
  $('intro').hidden = true;
  $('copy').hidden = $('report').hidden = false;
  $('state').textContent = '分析完成';
  snapshot(data);
  renderStats(data.stats);
  renderGaps($('gaps'), data.gaps);
  renderAI(data);
  renderPaths(data.paths || []);
  schedulePoll(epoch);
}

async function openReport(id) {
  const epoch = stopPolling();
  clearReport();
  $('intro').hidden = !!id;
  $('state').textContent = id ? '讀取中…' : '尚未分析';
  if (!id) return;
  try {
    const data = await api('reports/' + encodeURIComponent(id));
    if (epoch === reportEpoch) displayReport(data, epoch);
  } catch (err) {
    if (epoch === reportEpoch) unavailable(id, err.message);
  }
  if (epoch === reportEpoch) $('report-title').scrollIntoView({ block: 'start' });
}

$('copy').onclick = async () => {
  const url = location.href;
  try {
    await navigator.clipboard.writeText(url);
    toast('已複製報告連結');
  } catch {
    window.prompt('複製報告連結', url);
  }
};

$('case').onsubmit = async event => {
  event.preventDefault();
  if (!selected || submitting) return;
  const changes = [...$('changes').children].map(readChange);
  const request = {
    environment: scope.environment, at: catalog.at, versions: scope.versions || {},
    operation: selected.id, version: selected.version, mode: $('mode').value, changes
  };
  const epoch = stopPolling();
  error('case-error');
  submitting = true;
  controls();
  try {
    const data = await api('reports', request);
    if (epoch !== reportEpoch) return;
    history.pushState(null, '', '/?' + new URLSearchParams({ report: data.id }));
    displayReport(data, epoch);
    $('report-title').focus({ preventScroll: true });
    $('report-title').scrollIntoView({ block: 'start' });
  } catch (err) {
    if (epoch === reportEpoch) {
      error('case-error', err.message);
      schedulePoll(epoch);
    }
  } finally {
    submitting = false;
    controls();
  }
};

function restoreLocation() {
  openReport(new URLSearchParams(location.search).get('report'));
}
window.addEventListener('popstate', restoreLocation);

// Only enabled providers participate in validation or the full settings update.
let providers = [];
let settingsEpoch = 0;

function refreshDefaults(value = $('default-mode').value) {
  const enabled = providers.filter(p => p.enabled.checked).map(p => p.mode);
  modeOptions($('default-mode'), enabled, value);
}

function providerEditor(mode, config) {
  const enabled = el('input');
  enabled.type = 'checkbox';
  enabled.checked = !!config;
  const fields = el('fieldset', 'provider-fields stack');
  const panel = el('section', 'provider', el('label', 'provider-head', enabled, modes[mode]), fields);
  const inputs = {};
  function input(name, label, placeholder, type = 'text', required = true) {
    const node = el('input');
    node.type = type;
    node.required = required;
    node.autocomplete = 'off';
    node.spellcheck = false;
    node.placeholder = placeholder;
    node.value = config?.[name] ?? (name === 'timeout' ? 60 : '');
    inputs[name] = node;
    return el('label', '', label, node);
  }
  fields.append(input('url', mode === 'a2a' ? 'A2A HTTP+JSON 基底網址（含版本）' : '服務根網址（省略 /v1）', 'https://…', 'url'));
  if (mode === 'llm') fields.append(input('model', '模型', '模型名稱'));
  if (mode === 'corgi') {
    fields.append(el('div', 'pair', input('project', 'Project', '專案名稱'), input('alias', 'Agent 別名', '發布別名')));
  }
  fields.append(el('div', 'pair',
    input('keyEnv', '金鑰環境變數', 'API_KEY', 'text', false),
    input('timeout', '逾時秒數', '60', 'number')));
  inputs.keyEnv.pattern = '[A-Za-z_][A-Za-z0-9_]*';
  inputs.keyEnv.title = '請填環境變數名稱，不可輸入金鑰內容';
  inputs.timeout.min = '1';
  inputs.timeout.max = '3600';
  if (!inputs.timeout.valueAsNumber) inputs.timeout.value = '60';
  inputs.timeout.step = '1';
  const note = el('span', 'hint');
  note.setAttribute('role', 'status');
  const test = button('outline', '測試連線', async () => {
    if (Object.values(inputs).some(node => !node.reportValidity())) return;
    const payload = read();
    test.disabled = true;
    note.textContent = '測試中…';
    try {
      const result = await api('settings/test', payload);
      if (JSON.stringify(payload) === JSON.stringify(read())) {
        note.textContent = result.message || (result.ok === false ? '連線失敗' : '連線成功');
      }
    } catch (err) {
      if (JSON.stringify(payload) === JSON.stringify(read())) note.textContent = err.message;
    } finally {
      test.disabled = false;
    }
  });
  fields.append(el('div', 'test-row', test, note));
  test.disabled = catalog.demo;
  fields.oninput = () => { note.textContent = ''; };
  function read() {
    const data = { mode };
    for (const [key, node] of Object.entries(inputs)) data[key] = key === 'timeout' ? node.valueAsNumber : node.value.trim();
    return data;
  }
  function toggle() {
    fields.hidden = fields.disabled = !enabled.checked;
  }
  enabled.onchange = () => { toggle(); refreshDefaults(); };
  toggle();
  $('providers').append(panel);
  return { mode, enabled, read };
}

$('admin').onclick = async () => {
  const epoch = ++settingsEpoch;
  const load = async () => {
    error('settings-error');
    $('save').disabled = true;
    $('default-mode').replaceChildren();
    $('providers').replaceChildren('讀取中…');
    try {
      const data = await api('settings');
      if (epoch !== settingsEpoch) return;
      $('providers').replaceChildren();
      providers = ['llm', 'a2a', 'corgi'].map(mode =>
        providerEditor(mode, data.providers?.find(p => p.mode === mode)));
      refreshDefaults(data.defaultMode);
      $('demo-settings').hidden = !catalog.demo;
      $('save').disabled = catalog.demo;
    } catch (err) {
      if (epoch !== settingsEpoch) return;
      $('providers').replaceChildren();
      error('settings-error', err.message, load);
    }
  };
  $('settings').showModal();
  await load();
};
$('settings').onclose = () => {
  settingsEpoch++;
  $('settings-form').querySelector('.modal-body').inert = false;
  $('providers').replaceChildren();
  providers = [];
};
$('settings-form').onsubmit = async event => {
  event.preventDefault();
  if ($('save').disabled) return;
  const epoch = settingsEpoch;
  const data = {
    defaultMode: $('default-mode').value,
    providers: providers.filter(p => p.enabled.checked).map(p => p.read())
  };
  $('save').disabled = true;
  $('settings-form').querySelector('.modal-body').inert = true;
  error('settings-error');
  try {
    await api('settings', data, 'PUT');
    catalog.modes = data.providers.map(p => p.mode);
    catalog.defaultMode = data.defaultMode;
    modeOptions($('mode'), catalog.modes, catalog.defaultMode);
    if (epoch === settingsEpoch) $('settings').close();
    toast('已儲存 AI 設定');
  } catch (err) {
    if (epoch !== settingsEpoch) return;
    $('save').disabled = false;
    error('settings-error', err.message);
    $('settings-error').scrollIntoView({ block: 'nearest' });
  } finally {
    if (epoch === settingsEpoch) $('settings-form').querySelector('.modal-body').inert = false;
  }
};

controls(true);
loadCatalog();
restoreLocation();
