import { live, say, setAttr, setText, t } from './i18n.js';
import { showIdentity, showSignIn } from './shell.js';
import { $, arrowKeys, button, clearFilters, copyText, date, el, error, gapTexts, icon, onShortcut, options, pagedList, reason, renderGaps, request } from './ui.js';
import { basisTag, copyField, facts, identity, listText, protocolTag, sites, tableRow, versionTag } from './explore-parts.js';
import { openScope } from './scope.js';
import {
  LIMITS, buildInside, buildModel, expand, findOperation, overviewView, readState, searchOperations, serviceView, walk, writeState
} from './graph-model.js';
import { createGraph } from './graph-view.js';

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
/* Loading and address */

async function load(next) {
  const turn = ++epoch;
  loading?.abort();
  loading = new AbortController();
  document.body.setAttribute('aria-busy', 'true');
  error('load-error');
  if (!data) setText($('state'), () => t('explore.loading'));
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
    else setText($('state'), () => t('explore.failed'));
    error('load-error', reason(err), () => load(next));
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
      error('load-error', reason(err), () => load(state));
      return;
    }
    answer = { state: 'unavailable', gaps: [reason(err)] };
  }
  if (inside !== asked) return;
  inside = { key: op.key, state: answer.state, gaps: gapTexts(answer) };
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
  const { state: result, truncated } = inside;
  const gaps = () => (inside?.gaps || []).map(say);
  const known = { loading: 'explore.inside.loading', restricted: 'explore.inside.restricted' }[result];
  const text = known ? () => t(known) : {
    unavailable: () => (gaps().length ? t('explore.inside.because', { reason: gaps().join(' ') }) : t('explore.inside.unavailable')),
    available: () => [truncated && t('explore.inside.truncated'), ...gaps()].filter(Boolean).join(' ')
  }[result];
  const note = el('p', 'hint', text);
  note.id = 'inside-note';
  note.setAttribute('role', 'status');
  return note.textContent ? note : null;
}

/* Scope and directory */

function renderScope() {
  showIdentity(data);
  const environments = new Set([data.environment, ...data.environments]);
  options($('environment'), Object.fromEntries([...environments].map(e => [e, e])), data.environment);
  $('environment').disabled = $('scope-open').disabled = $('copy').disabled = false;
  const pinned = state.versions ? Object.keys(JSON.parse(state.versions)).length : 0;
  const { at } = data;
  setText($('scope-summary'), () => [
    t('explore.at', { at: date(at) }), pinned && t('common.pinned', { count: pinned })
  ].filter(Boolean).join(' · '));
  options($('service'), Object.fromEntries([['', () => t('explore.directory.services')], ...[...model.services.keys()].map(s => [s, s])]), $('service').value);
  renderGaps($('gaps'), data);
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
  const counts = { count: found.length, total: model.operations.length };
  setText($('matches'), () => t(counts.count < counts.total ? 'explore.directory.countOf' : 'explore.directory.count', counts));
  const empty = el('li', 'empty', () => t('explore.directory.none'));
  if (!found.length && model.operations.length) {
    empty.append(clearFilters([$('query'), $('service'), $('protocol')], renderDirectory));
  }
  pagedList($('results'), $('results-pages'), found, op => {
    const counts = el('span', 'counts',
      el('span', '', () => t('explore.directory.callers') + ' ', el('b', '', op.callers)),
      el('span', '', () => t('explore.directory.callees') + ' ', el('b', '', op.callees)));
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
onShortcut('k', $('shortcut'), () => {
  if (document.body.classList.contains('no-directory')) $('toggle-directory').click();
  $('query').focus();
  $('query').select();
});
arrowKeys($('query'), $('results'));

/* Current view */

function show({ replace = false } = {}) {
  let missing = '';
  const start = focused();
  if (state.focus && !start) missing = () => t('explore.missingStart');
  else if (state.service && !model.services.has(state.service)) missing = () => t('explore.missingService');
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
  setText($('stage-title'), start?.name || service || (() => t('explore.overview')));
  $('stage-title').classList.toggle('mono', !!start);
  setText(document.querySelector('title'), () => (start?.name || service || t('explore.name')) + ' · Bloodhound');
  $('trail').replaceChildren(...[
    start || service ? button('link', () => t('explore.overviewLink'), () => go({ focus: '', version: '', service: '' })) : el('span', '', () => t('explore.overviewLink')),
    start && button('link', start.service, () => openService(start.service))
  ].filter(Boolean));
  $('direction').hidden = $('depth-group').hidden = !start;
  document.querySelector(`[name="direction"][value="${state.direction}"]`).checked = true;
  const { depth } = state;
  setText($('depth'), () => t('explore.depth', { count: depth }));
  $('depth-down').disabled = state.depth <= 1;
  $('depth-up').disabled = state.depth >= LIMITS.depth;
  // Small screens only get the list. The address keeps the choice for wider ones.
  const shape = narrow.matches ? 'list' : state.view || 'graph';
  $('views').hidden = narrow.matches;
  document.querySelector(`[name="view"][value="${shape}"]`).checked = true;
  const unit = start || service ? 'explore.count.nodes' : 'explore.count.services';
  const limit = current.sizeLimited ? 'explore.sizeLimit' : current.depthLimited && 'explore.depthLimit';
  const { nodes, links, methods } = current;
  $('state').replaceChildren(live(() => t('explore.state', {
    nodes: t(unit, { count: nodes.length }), links: t('explore.count.links', { count: links.length })
  })),
    ...(methods ? [' · ', live(() => t('explore.stateMethods', { count: methods }))] : []),
    ...(limit ? [' · ', el('span', 'limit', () => t(limit))] : []));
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
    entries.unshift(el('li', '', swatch, () => t('explore.legend.start')));
  }
  const rest = busy.size - entries.length + (start ? 1 : 0);
  if (rest) entries.push(el('li', '', el('span', 'swatch'), () => t('explore.legend.rest', { count: rest })));
  $('legend-services').replaceChildren(...entries);
  $('legend-method').hidden = !current.methods;
}

function renderGraph(start) {
  assignColors(start);
  setAttr($('graph'), 'aria-label', () => t('explore.graphLabel', { state: $('state').textContent }));
  graph.show(current, { focus: start?.key, colors });
}

function level(node) {
  if (!focused()) return node.item.operations ? t('explore.level.operations', { count: node.item.operations.length })
    : t(node.item.service === state.service ? 'explore.level.inService' : 'explore.level.peer');
  if (node.item.internal) return node.level === 1 ? t('explore.level.entry') : t('explore.level.inside', { level: node.level });
  if (!node.level) return t('explore.level.start');
  return t(node.level < 0 ? 'explore.level.caller' : 'explore.level.callee', { level: Math.abs(node.level) });
}

function renderList() {
  const { nodes, links } = current;
  setText($('nodes-title'), () => t('explore.table.nodesCount', { count: nodes.length }));
  setText($('links-title'), () => t('explore.table.linksCount', { count: links.length }));
  const empty = text => {
    const cell = el('td', 'empty', text);
    cell.colSpan = 4;
    return el('tr', '', cell);
  };
  const name = item => button('link mono', item.name, () => select(item, true));
  pagedList($('nodes'), $('nodes-pages'), current.nodes, node => {
    const { item } = node;
    const row = tableRow($('nodes'), el('td', '', name(item)), el('td', '', item.service),
      el('td', 'mono', item.version || '—'), el('td', '', () => level(node)));
    row.dataset.key = item.key;
    row.classList.toggle('method', !!item.internal);
    return row;
  }, { empty: empty(() => t('explore.table.noNodes')), onPage: markSelected });
  pagedList($('links'), $('links-pages'), current.links, link => tableRow($('links'),
    el('td', '', name(link.caller)), el('td', '', name(link.callee)),
    el('td', '', basisTag(link.basis)), el('td', '', link.basis === 'entry' ? el('span', 'hint', '—') : link.sites ? sites(link) : () => t('explore.table.relations', { count: link.count }))),
  { empty: empty(() => t('explore.table.noLinks')) });
}

const cameraButton = item => {
  const b = button('outline camera-focus', () => t('explore.camera.focus'), () => graph.center(item.key));
  b.prepend(icon('focus'));
  return b;
};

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
  setText($('detail-title'), () => t(item ? 'explore.detail.title' : 'explore.detail.guide'));
  $('detail').replaceChildren(...(!item ? guide() : item.internal ? methodDetail(item)
    : item.operations ? serviceDetail(item) : operationDetail(item)));
  if (move && narrow.matches) $('detail-title').focus();
}

function guide() {
  return [
    el('p', '', () => t('explore.detail.guideNodes')),
    el('p', '', () => t('explore.detail.guideSelect'))
  ];
}

function peers(name, links, side, describe) {
  const list = el('ul', 'peers');
  const nav = el('nav', 'page-nav');
  setAttr(nav, 'aria-label', () => t(`explore.peers.${name}.pages`));
  pagedList(list, nav, links, link => {
    const peer = link[side];
    return el('li', '', el('div', 'peer', button('link mono', peer.name, () => openItem(peer)), basisTag(link.basis)),
      describe(link, peer));
  }, { empty: el('li', 'hint', () => t(`explore.peers.${name}.none`)) });
  return el('section', 'relations', el('h3', '', () => t('explore.peers.' + name) + ' ', el('span', 'count', links.length)), list, nav);
}

function operationDetail(op) {
  const start = focused() === op;
  const blocked = op.protocol === 'ui';
  const reason = el('p', 'hint', () => t('explore.detail.noStart'));
  reason.id = 'case-reason';
  const analyze = button('primary', () => t('explore.detail.analyze'), () => {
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
    op.parallel ? el('p', 'hint', () => t('explore.detail.parallel')) : null,
    el('div', 'actions', analyze, start ? null : button('outline', () => t('explore.detail.setStart'), () => openOperation(op)),
      start && op.protocol !== 'sap' ? insideButton(op) : null, cameraButton(op)),
    start ? insideNote() : null,
    blocked ? reason : null,
    peers('callers', op.in, 'caller', describe),
    peers('callees', op.out, 'callee', describe),
    start && inside?.unlocated?.length ? peers('unlocated', inside.unlocated, 'callee', describe) : null,
    el('section', 'relations', copyField('id', op.id), copyField('version', op.version))
  ].filter(Boolean);
}

function insideButton(op) {
  const b = button('outline', () => t(inside ? 'explore.detail.collapseInside' : 'explore.detail.expandInside'), () => toggleInside(op));
  b.id = 'inside';
  b.prepend(icon('code'));
  return b;
}

function methodDetail(item) {
  const describe = (link, peer) => el('div', 'meta', peer.service,
    link.basis === 'entry' ? el('span', 'hint', () => t('explore.detail.entered')) : sites(link));
  return [
    identity(item),
    el('div', 'actions', cameraButton(item)),
    peers('callers', item.in, 'caller', describe),
    peers('callees', item.out, 'callee', describe),
    el('section', 'relations', copyField('fullName', item.full),
      copyField('location', item.file + ':' + item.line + (item.endLine > item.line ? '-' + item.endLine : '')))
  ];
}

function serviceDetail(item) {
  const describe = link => el('div', 'meta', () => t('explore.table.relations', { count: link.count }));
  return [
    identity(item),
    facts([[() => t('explore.detail.internalCalls'), () => t('explore.detail.internalCount', { count: item.internal })]]),
    state.service === item.name && !state.focus ? null
      : el('div', 'actions', button('primary', () => t('explore.detail.openService'), () => openService(item.name)), cameraButton(item)),
    peers('callerServices', item.in, 'caller', describe),
    peers('calleeServices', item.out, 'callee', describe)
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

// The server's timestamp pins the shared view, so later deployments do not shift it.
$('copy').onclick = () => copyText(location.origin + address({ ...state, at: data.at }), () => t('common.linkCopied'));
$('copy-list').onclick = () => copyText(listText({
  title: $('stage-title').textContent, scope: t('explore.listing.scope', { environment: data.environment, at: date(data.at) }),
  summary: $('state').textContent, links: current.links, caveat: $('caveat').textContent
}), () => t('explore.listCopied'));

load(state);
