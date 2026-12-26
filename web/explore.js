import { showIdentity, showSignIn } from './shell.js';
import { $, clearFilters, request, button, date, el, error, icon, options, pagedList, renderGaps, toast } from './ui.js';
import { openScope } from './scope.js';
import {
  LIMITS, buildInside, buildModel, expand, findOperation, overviewView, readState, searchOperations, serviceView, walk, writeState
} from './graph-model.js';
import { createGraph } from './graph-view.js';

const protocols = { http: 'HTTP', sap: 'SAP RFC', ui: '前端功能' };
const bases = { call: '直接呼叫', inferred: '推論', entry: '入口' };
const methodKinds = { method: '方法', function: '函式', component: '元件', file: '檔案' };
// Checked for color vision against the dark canvas. Yellow is kept for the start.
const palette = ['#338ced', '#e76624', '#00a888', '#eb6263', '#1899c4', '#e24d8b', '#0aac23', '#9887ef'];
const narrow = matchMedia('(max-width: 900px)');

let state = readState(location.search);
let data, model, current, selected, epoch = 0, loading;
// Methods of the current start. Collapsing drops them, so expanding checks access again.
let inside;
let colors = new Map();
const graph = createGraph($('graph'), {
  onSelect: item => select(item), onOpen: item => openItem(item), onZoom: percent => { $('zoom').textContent = percent + '%'; }
});

const focused = () => state.focus && findOperation(model, state.focus, state.version);
const versionTag = op => el('span', 'mono hint version', op.version.length > 16 ? op.version.slice(0, 10) + '…' : op.version);
const protocolTag = op => el('span', 'protocol ' + op.protocol, protocols[op.protocol] || op.protocol, op.module ? ' · ' + op.module : '');
const place = site => site.file + (site.line ? ':' + site.line : '') + (site.symbol ? ' ' + site.symbol : '');

/* Loading and address */

async function load(next) {
  const turn = ++epoch;
  loading?.abort();
  loading = new AbortController();
  document.body.setAttribute('aria-busy', 'true');
  error('load-error');
  if (!data) $('state').textContent = '讀取呼叫關係中…';
  const params = new URLSearchParams();
  for (const key of ['environment', 'at', 'versions']) if (next[key]) params.set(key, next[key]);
  try {
    const response = await request('graph?' + params, { signal: loading.signal });
    if (turn !== epoch) return;
    data = response.data;
    collapse();
    model = buildModel(data);
    state = { ...next, environment: data.environment };
    renderScope();
    renderDirectory();
    show({ replace: true });
  } catch (err) {
    if (turn !== epoch) return;
    if (err.status === 401) {
      if (!data) showSignIn();
      clear();
    }
    if (data) $('environment').value = data.environment;
    else $('state').textContent = '無法取得呼叫關係';
    error('load-error', err.message, () => load(next));
  } finally {
    if (turn === epoch) document.body.removeAttribute('aria-busy');
  }
}

// Nothing already on screen may outlive a lost authorization.
function clear() {
  collapse();
  showIdentity({ project: '', user: '' });
  data = model = current = selected = undefined;
  for (const id of ['results', 'nodes', 'links', 'detail', 'gaps', 'trail', 'matches']) $(id).replaceChildren();
  for (const id of ['canvas-area', 'list-area', 'results-pages', 'direction', 'depth-group']) $(id).hidden = true;
  graph.show({ nodes: [], links: [] }, { colors });
  $('copy').disabled = $('scope-open').disabled = $('environment').disabled = true;
}

const address = values => {
  const search = writeState(values);
  return location.pathname + (search ? '?' + search : '');
};

function go(change) {
  state = { ...state, ...change };
  show();
}
const openOperation = op => go({ focus: op.id, version: op.version, service: '' });
const openService = name => go({ service: name, focus: '', version: '' });
const openItem = item => (item.internal ? select(item) : item.operations ? openService(item.name) : openOperation(item));

window.addEventListener('popstate', () => {
  const next = readState(location.search);
  const moved = !data || ['at', 'versions'].some(key => (next[key] || '') !== (state[key] || '')) ||
    (next.environment || data.environment) !== state.environment;
  if (moved) load(next);
  else {
    state = { ...next, environment: state.environment };
    show({ replace: true });
  }
});

/* Methods inside the start */

function collapse() {
  inside?.loading?.abort();
  inside = undefined;
}

async function toggleInside(op) {
  if (inside) {
    collapse();
    showInside();
    return;
  }
  const asked = inside = { key: op.key, state: 'loading', loading: new AbortController() };
  showInside();
  let answer;
  try {
    const { service, id: operation, version, protocol } = op;
    const response = await request('graph/internals?' + new URLSearchParams({ service, operation, version, protocol }),
      { signal: asked.loading.signal });
    answer = response.data;
  } catch (err) {
    if (inside !== asked) return;
    if (err.status === 401) {
      clear();
      error('load-error', err.message, () => load(state));
      return;
    }
    answer = { state: 'unavailable', gaps: [err.message] };
  }
  if (inside !== asked) return;
  inside = { key: op.key, state: answer.state, gaps: answer.gaps };
  if (answer.state === 'available') Object.assign(inside, buildInside(op, answer));
  showInside();
}

// Redraw around the start without losing the keyboard position on the button.
function showInside() {
  const kept = selected;
  const held = document.activeElement?.id === 'inside';
  show({ replace: true });
  if (kept && kept !== selected && !kept.internal) select(kept);
  if (held) $('inside')?.focus();
}

function insideNote() {
  if (!inside) return null;
  const text = {
    loading: '讀取內部方法中…',
    restricted: '內部方法只提供給原始碼讀者。請向站點管理者申請，跨服務關係仍可使用。',
    unavailable: inside.gaps?.length ? inside.gaps.join(' ') + ' 跨服務關係仍可使用。' : '無法取得這個版本的內部方法。',
    available: [inside.truncated && '內部方法已到顯示上限，仍有未展開的呼叫。', ...(inside.gaps || [])].filter(Boolean).join(' ')
  }[inside.state];
  const note = el('p', 'hint', text);
  note.id = 'inside-note';
  note.setAttribute('role', 'status');
  return text ? note : null;
}

/* Scope and directory */

function renderScope() {
  showIdentity(data);
  const environments = new Set([data.environment, ...data.environments]);
  options($('environment'), Object.fromEntries([...environments].map(e => [e, e])), data.environment);
  $('environment').disabled = $('scope-open').disabled = $('copy').disabled = false;
  const pinned = state.versions ? Object.keys(JSON.parse(state.versions)).length : 0;
  $('scope-summary').textContent = [
    '資料時間 ' + date(data.at), pinned && pinned + ' 個服務指定版本'
  ].filter(Boolean).join(' · ');
  options($('service'), Object.fromEntries([['', '所有服務'], ...[...model.services.keys()].map(s => [s, s])]), $('service').value);
  renderGaps($('gaps'), data.gaps);
}

$('environment').onchange = () => load({ ...state, environment: $('environment').value });
$('scope-open').onclick = () => {
  const scope = { environment: state.environment, at: state.at };
  if (state.versions) scope.versions = JSON.parse(state.versions);
  openScope(scope, model.operations, next => load({
    ...state, at: next.at || '', versions: next.versions && JSON.stringify(next.versions)
  }));
};

function renderDirectory() {
  if (!model) return;
  const found = searchOperations(model, {
    query: $('query').value, service: $('service').value, protocol: $('protocol').value, sort: $('sort').value
  });
  $('matches').textContent = found.length + ' 項操作' +
    (found.length < model.operations.length ? '，共 ' + model.operations.length + ' 項' : '');
  const empty = el('li', 'empty', '沒有符合的操作。');
  if (!found.length && model.operations.length) {
    empty.append(clearFilters([$('query'), $('service'), $('protocol')], renderDirectory));
  }
  pagedList($('results'), $('results-pages'), found, op => {
    const counts = el('span', 'counts',
      el('span', '', '呼叫端 ', el('b', '', op.callers)), el('span', '', '被呼叫端 ', el('b', '', op.callees)));
    const row = button('result', el('span', 'op',
      el('span', 'meta', protocolTag(op), op.service, versionTag(op)), el('strong', 'mono', op.name), counts),
    () => {
      openOperation(op);
      markDirectory();
      if (narrow.matches) $('stage-title').focus();
    });
    row.dataset.key = op.key;
    return el('li', '', row);
  }, { empty, onPage: markDirectory });
}

function markDirectory() {
  const key = model && focused()?.key;
  for (const row of $('results').querySelectorAll('.result')) {
    if (row.dataset.key === key) row.setAttribute('aria-current', 'true');
    else row.removeAttribute('aria-current');
  }
}

$('query').oninput = $('service').onchange = $('protocol').onchange = $('sort').onchange = renderDirectory;
if (/Mac|iPhone|iPad/.test(navigator.platform)) $('shortcut').textContent = '⌘ K';
document.addEventListener('keydown', event => {
  if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey || event.key.toLowerCase() !== 'k') return;
  event.preventDefault();
  if (document.querySelector('dialog[open]')) return;
  if (document.body.classList.contains('no-directory')) $('toggle-directory').click();
  $('query').focus();
  $('query').select();
});
$('query').onkeydown = event => {
  if (event.key !== 'Enter' || event.isComposing) return;
  $('results').querySelector('.result')?.click();
};

/* Current view */

function show({ replace = false } = {}) {
  let missing = '';
  const start = focused();
  if (state.focus && !start) missing = '連結指定的起點不在目前範圍。可能是版本已更換或沒有讀權，請重新搜尋。';
  else if (state.service && !model.services.has(state.service)) missing = '連結指定的服務不在目前範圍，請重新選擇。';
  if (missing) state = { ...state, focus: '', version: '', service: '' };
  else if (start) state.version = start.version;
  error('notice', missing);

  const service = !start && state.service;
  if (inside && inside.key !== start?.key) collapse();
  if (start) current = walk(model, start, state.direction, state.depth);
  else if (service) current = serviceView(model, service);
  else current = overviewView(model);
  if (inside?.state === 'available') current = expand(current, start, inside);

  const url = address(state);
  if (url !== location.pathname + location.search) {
    history[replace ? 'replaceState' : 'pushState'](null, '', url);
  }
  $('stage-title').textContent = start ? start.name : service || '服務總覽';
  $('stage-title').classList.toggle('mono', !!start);
  document.title = (start?.name || service || '架構探索') + ' · Bloodhound';
  $('trail').replaceChildren(...[
    start || service ? button('link', '總覽', () => go({ focus: '', version: '', service: '' })) : el('span', '', '總覽'),
    start && button('link', start.service, () => openService(start.service))
  ].filter(Boolean));
  $('direction').hidden = $('depth-group').hidden = !start;
  document.querySelector(`[name="direction"][value="${state.direction}"]`).checked = true;
  $('depth').value = state.depth + ' 層';
  $('depth-down').disabled = state.depth <= 1;
  $('depth-up').disabled = state.depth >= LIMITS.depth;
  // Small screens only get the list. The address keeps the choice for wider ones.
  const shape = narrow.matches ? 'list' : state.view || 'graph';
  $('views').hidden = narrow.matches;
  document.querySelector(`[name="view"][value="${shape}"]`).checked = true;
  const unit = start || service ? '個節點' : '個服務';
  const limit = current.sizeLimited ? '已到顯示上限，仍有未顯示的關係'
    : current.depthLimited && '已到深度上限，仍有未展開的關係';
  $('state').replaceChildren(current.nodes.length + ' ' + unit + ' · ' + current.links.length + ' 條關係',
    ...(current.methods ? [' · 含 ' + current.methods + ' 個內部方法'] : []),
    ...(limit ? [' · ', el('span', 'limit', limit)] : []));
  markDirectory();
  $('canvas-area').hidden = shape !== 'graph';
  document.body.classList.toggle('immersive', shape === 'graph');
  $('list-area').hidden = shape !== 'list';
  if (shape === 'graph') renderGraph(start);
  else renderList();
  select(start || (service && model.overview.get(service)));
}

// A service keeps its color while it stays on screen. Later ones share a neutral tone.
function assignColors(start) {
  const busy = new Map();
  for (const { item } of current.nodes) busy.set(item.service, (busy.get(item.service) || 0) + 1);
  const kept = new Map([...colors].filter(([service]) => busy.has(service)));
  const free = palette.filter(color => ![...kept.values()].includes(color));
  for (const [service] of [...busy].sort((a, b) => b[1] - a[1])) {
    if (!kept.has(service) && free.length) kept.set(service, free.shift());
  }
  colors = kept;
  const entries = [...busy.keys()].filter(service => colors.has(service)).map(service => {
    const swatch = el('span', 'swatch');
    swatch.style.backgroundColor = colors.get(service);
    return el('li', '', swatch, service);
  });
  if (start) {
    const swatch = el('span', 'swatch');
    swatch.classList.add('start');
    entries.unshift(el('li', '', swatch, '起點'));
  }
  const rest = busy.size - entries.length + (start ? 1 : 0);
  if (rest) entries.push(el('li', '', el('span', 'swatch'), '其他 ' + rest + ' 個服務'));
  $('legend-services').replaceChildren(...entries);
  $('legend-method').hidden = !current.methods;
}

function renderGraph(start) {
  assignColors(start);
  $('graph').setAttribute('aria-label', '呼叫關係圖，' + $('state').textContent + '。相同內容可切換為清單。');
  graph.show(current, { focus: start?.key, colors });
}

function level(node) {
  if (!focused()) return node.item.operations ? node.item.operations.length + ' 項操作' : node.item.service === state.service ? '服務內' : '直接對端';
  if (node.item.internal) return node.level === 1 ? '內部入口' : '內部第 ' + node.level + ' 層';
  if (!node.level) return '起點';
  return (node.level < 0 ? '呼叫端' : '被呼叫端') + '第 ' + Math.abs(node.level) + ' 層';
}

function tableRow(body, ...cells) {
  const headings = body.closest('table').tHead.rows[0].cells;
  cells.forEach((cell, i) => { cell.dataset.label = headings[i].textContent; });
  return el('tr', '', ...cells);
}

function renderList() {
  $('nodes-title').textContent = '節點 ' + current.nodes.length;
  $('links-title').textContent = '關係 ' + current.links.length;
  const empty = text => {
    const cell = el('td', 'empty', text);
    cell.colSpan = 4;
    return el('tr', '', cell);
  };
  const name = item => button('link mono', item.name, () => select(item, true));
  pagedList($('nodes'), $('nodes-pages'), current.nodes, node => {
    const { item } = node;
    const row = tableRow($('nodes'), el('td', '', name(item)), el('td', '', item.service),
      el('td', 'mono', item.version || '—'), el('td', '', level(node)));
    row.dataset.key = item.key;
    row.classList.toggle('method', !!item.internal);
    return row;
  }, { empty: empty('目前範圍沒有操作'), onPage: markSelected });
  pagedList($('links'), $('links-pages'), current.links, link => tableRow($('links'),
    el('td', '', name(link.caller)), el('td', '', name(link.callee)),
    el('td', '', basisTag(link.basis)), el('td', '', link.basis === 'entry' ? el('span', 'hint', '—') : link.sites ? sites(link) : link.count + ' 條操作關係')),
  { empty: empty('索引中找不到關係') });
}

function identity(item) {
  const image = item.operations ? 'server' : item.protocol === 'ui' ? 'screen' : item.protocol === 'sap' ? 'box' : 'code';
  const about = item.internal ? item.service + ' · 內部' + (methodKinds[item.kind] || '方法') : item.operations ? item.operations.length + ' 項操作'
    : item.service + ' · ' + (protocols[item.protocol] || item.protocol) + (item.module ? ' · ' + item.module : '');
  return el('div', 'identity', el('span', 'badge', icon(image)),
    el('div', '', el('p', 'detail-name' + (item.operations ? '' : ' mono'), item.name), el('p', 'hint', about)));
}

function copyField(label, value) {
  const copy = button('tool', icon('copy'), () => copyText(value, '已複製' + label));
  copy.setAttribute('aria-label', '複製' + label);
  return el('div', 'field', el('span', 'hint', label), el('div', 'value', el('code', 'mono', value), copy));
}

const cameraButton = item => {
  const b = button('outline camera-focus', '聚焦鏡頭', () => graph.center(item.key));
  b.prepend(icon('focus'));
  return b;
};

const basisTag = basis => el('span', 'basis ' + basis, bases[basis]);

function sites(link) {
  if (!link.sites.length) return el('span', 'hint', '沒有來源位置');
  const rest = link.siteCount - link.sites.length;
  return el('details', 'sites', el('summary', '', link.siteCount + ' 處來源'),
    el('ul', 'mono', ...link.sites.map(site => el('li', '', place(site))),
      rest > 0 ? el('li', 'hint', '另有 ' + rest + ' 處未列出') : null));
}

function markSelected() {
  for (const row of $('nodes').rows) row.classList.toggle('selected', !!selected && row.dataset.key === selected.key);
}

/* Detail */

function select(item, move = false) {
  selected = item;
  markSelected();
  graph.select(item?.key);
  $('center').disabled = !item;
  if (item) $('detail-title').className = 'hidden-label';
  else $('detail-title').className = '';
  $('detail-title').textContent = item ? '明細' : '如何閱讀';
  $('detail').replaceChildren(...(!item ? guide() : item.internal ? methodDetail(item)
    : item.operations ? serviceDetail(item) : operationDetail(item)));
  if (move && narrow.matches) $('detail-title').focus();
}

function guide() {
  return [
    el('p', '', '每個節點是一個服務，線由呼叫端指向被呼叫端。'),
    el('p', '', '選取節點可查看關係與來源。展開服務可看到其中的 API，也可以從目錄直接選一項操作作為起點。')
  ];
}

function facts(entries) {
  return el('dl', '', ...entries.flatMap(([term, value]) => [el('dt', '', term), el('dd', '', value)]));
}

function peers(title, links, side, describe) {
  const list = el('ul', 'peers');
  const nav = el('nav', 'page-nav');
  nav.setAttribute('aria-label', title + '分頁');
  pagedList(list, nav, links, link => {
    const peer = link[side];
    return el('li', '', el('div', 'peer', button('link mono', peer.name, () => openItem(peer)), basisTag(link.basis)),
      describe(link, peer));
  }, { empty: el('li', 'hint', '索引中找不到' + title) });
  return el('section', 'relations', el('h3', '', title + ' ', el('span', 'count', links.length)), list, nav);
}

function operationDetail(op) {
  const start = focused() === op;
  const blocked = op.protocol === 'ui';
  const reason = el('p', 'hint', '前端功能不能作為變更起點。請改選它呼叫的 API 或 RFC。');
  reason.id = 'case-reason';
  const analyze = button('primary', '建立變更案', () => {
    const versions = { ...JSON.parse(state.versions || '{}'), [op.service]: [op.version] };
    location.assign('/?' + new URLSearchParams({
      environment: data.environment, at: data.at, versions: JSON.stringify(versions), operation: op.id, version: op.version
    }));
  });
  analyze.disabled = blocked;
  if (blocked) analyze.setAttribute('aria-describedby', reason.id);
  const describe = (link, peer) => el('div', 'meta', peer.service, versionTag(peer), sites(link));
  return [
    identity(op),
    op.parallel ? el('p', 'hint', '目前範圍有這項操作的其他版本，各自列為一個節點。') : null,
    el('div', 'actions', analyze, start ? null : button('outline', '設為起點', () => openOperation(op)),
      start && op.protocol !== 'sap' ? insideButton(op) : null, cameraButton(op)),
    start ? insideNote() : null,
    blocked ? reason : null,
    peers('呼叫端', op.in, 'caller', describe),
    peers('被呼叫端', op.out, 'callee', describe),
    start && inside?.unlocated?.length ? peers('未能定位的對外呼叫', inside.unlocated, 'callee', describe) : null,
    el('section', 'relations', copyField('識別碼', op.id), copyField('版本', op.version))
  ].filter(Boolean);
}

function insideButton(op) {
  const b = button('outline', inside ? '收合內部方法' : '展開內部方法', () => toggleInside(op));
  b.id = 'inside';
  b.prepend(icon('code'));
  return b;
}

function methodDetail(item) {
  const describe = (link, peer) => el('div', 'meta', peer.service,
    link.basis === 'entry' ? el('span', 'hint', '由此進入') : sites(link));
  return [
    identity(item),
    el('div', 'actions', cameraButton(item)),
    peers('呼叫端', item.in, 'caller', describe),
    peers('被呼叫端', item.out, 'callee', describe),
    el('section', 'relations', copyField('完整名稱', item.full),
      copyField('位置', item.file + ':' + item.line + (item.endLine > item.line ? '-' + item.endLine : '')))
  ];
}

function serviceDetail(item) {
  const describe = link => el('div', 'meta', link.count + ' 條操作關係');
  return [
    identity(item),
    facts([['服務內互相呼叫', item.internal + ' 條']]),
    state.service === item.name && !state.focus ? null
      : el('div', 'actions', button('primary', '展開服務', () => openService(item.name)), cameraButton(item)),
    peers('呼叫端服務', item.in, 'caller', describe),
    peers('被呼叫端服務', item.out, 'callee', describe)
  ].filter(Boolean);
}

/* Controls */

$('depth-down').onclick = () => go({ depth: state.depth - 1 });
$('depth-up').onclick = () => go({ depth: state.depth + 1 });
for (const [id, name] of [['toggle-directory', 'no-directory'], ['toggle-detail', 'no-detail']]) {
  $(id).onclick = () => $(id).setAttribute('aria-expanded', !document.body.classList.toggle(name));
}
for (const name of ['flow', 'orbit']) {
  $(name).onclick = () => {
    const on = $(name).getAttribute('aria-pressed') !== 'true';
    $(name).setAttribute('aria-pressed', on);
    graph[name](on);
  };
}
$('direction').onchange = event => go({ direction: event.target.value });
$('views').onchange = event => go({ view: event.target.value });

$('zoom-in').onclick = () => graph.zoom(1.3);
$('zoom-out').onclick = () => graph.zoom(1 / 1.3);
$('reset').onclick = () => graph.reset();
$('center').onclick = () => selected && graph.center(selected.key);
narrow.addEventListener('change', () => model && show({ replace: true }));

async function copyText(text, done) {
  try {
    await navigator.clipboard.writeText(text);
    toast(done);
  } catch {
    window.prompt('無法使用剪貼簿，請手動複製', text);
  }
}
// The server's timestamp pins the shared view, so later deployments do not shift it.
$('copy').onclick = () => copyText(location.origin + address({ ...state, at: data.at }), '已複製連結');
$('copy-list').onclick = () => copyText([
  $('stage-title').textContent + '（' + data.environment + '，' + date(data.at) + '）', $('state').textContent,
  ...current.links.map(link => '- ' + [link.caller, link.callee]
    .map(item => (item.operations || item.internal ? item.name : item.service + ' ' + item.name + ' @ ' + item.version)).join(' → ') +
    '（' + bases[link.basis] + (link.sites?.length ? '，' + link.sites.map(place).join('、') : '') + '）'),
  $('caveat').textContent
].join('\n'), '已複製清單');

load(state);
