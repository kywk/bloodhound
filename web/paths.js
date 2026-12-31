import { $, button, el, icon, pagedList } from './ui.js';
import { kinds, verdicts } from './terms.js';

const verdictTones = { affected: 'danger', unknown: 'warning', excluded: 'success' };

function hopRow(hop, index, sourceButton) {
  return el('li', 'hop', el('span', 'hop-number', index + 1),
    el('div', 'hop-content',
      el('div', 'hop-heading', el('strong', '', hop.service), el('code', '', hop.operation),
        el('span', 'mono hint', hop.version)),
      el('p', '', hop.field ? el('code', 'field', hop.field) : null, hop.use),
      hop.evidenceId ? sourceButton(hop.evidenceId, true) : el('span', 'hint', '此跳未附證據')));
}

function pathSummary(path, changes) {
  const status = Object.hasOwn(verdicts, path.status) ? path.status : 'unknown';
  const hops = path.hops;
  const refs = path.changes.map(i => {
    const change = changes[i];
    return el('span', 'change-ref', '#' + (i + 1), ' ', change.field || kinds[change.kind]);
  });
  const route = el('span', 'route');
  const arrow = () => {
    const node = icon('arrow');
    node.setAttribute('role', 'img');
    node.setAttribute('aria-label', '到');
    node.removeAttribute('aria-hidden');
    return node;
  };
  const badge = el('span', 'status ds-status', icon(status), verdicts[status]);
  badge.dataset.tone = verdictTones[status];
  const end = hops.at(-1);
  const combined = refs.length > 1;
  if (combined) {
    route.append('共同用途', arrow(), end.service);
  } else {
    hops.forEach((hop, i) => {
      if (i) route.append(arrow());
      route.append(el('span', '', hop.service || hop.operation));
    });
  }
  const count = combined ? refs.length + ' 條來源' : hops.length + ' 跳';
  return el('summary', '',
    el('span', 'path-top', badge,
      route, el('span', 'hint', count)),
    el('span', 'change-refs', ...refs, end && el('span', 'endpoint', combined ? '' : end.use + ' · ', end.operation)),
    path.risk ? el('span', 'risk', icon('warn'), path.risk) : null,
    el('span', 'reason', path.reason));
}

// Combined findings concatenate independent chains in change order.
// Restart the numbering at each origin rather than implying a call between them.
function timelines(path, changes, sourceButton) {
  const content = document.createDocumentFragment();
  let list;
  let chain = 0;
  for (const hop of path.hops) {
    if (!list || hop.use === '上游變更') {
      if (path.changes.length > 1) {
        const i = path.changes[chain++];
        content.append(el('div', 'chain-label', '變更 ' + (i + 1), ' · ', changes[i].field));
      }
      list = el('ol', 'hops');
      content.append(list);
    }
    list.append(hopRow(hop, list.childElementCount, sourceButton));
  }
  return content;
}

// Keep expansion state by path identity across pages. A collapsed path needs
// neither a timeline nor source button listeners until the reader opens it.
function pathCard(path, changes, expanded, sourceButton, onToggle) {
  const card = el('details', 'path', pathSummary(path, changes));
  function showHops() {
    if (card.childElementCount === 1) {
      card.append(timelines(path, changes, sourceButton));
    }
  }
  card.open = expanded.has(path);
  if (card.open) showHops();
  card.ontoggle = () => {
    if (!card.isConnected) return;
    if (card.open) {
      expanded.add(path);
      showHops();
    } else {
      expanded.delete(path);
    }
    onToggle();
  };
  return card;
}

function matches(path, term) {
  const contains = value => value?.toLowerCase().includes(term);
  return contains(path.reason) || contains(path.risk) || path.hops.some(hop =>
    contains(hop.service) || contains(hop.operation) || contains(hop.field) ||
    contains(hop.version) || contains(hop.use));
}

function groupPaths(paths, term) {
  const found = term ? paths.filter(path => matches(path, term)) : paths;
  const groups = { all: found, affected: [], unknown: [], excluded: [], risk: [], combined: [] };
  for (const path of found) {
    const key = Object.hasOwn(verdicts, path.status) ? path.status : 'unknown';
    groups[key].push(path);
    if (path.risk) groups.risk.push(path);
    if (path.changes.length > 1) groups.combined.push(path);
  }
  return groups;
}

function pathFilters(all, select) {
  const filters = el('div', 'ds-switch');
  filters.id = 'filters';
  filters.setAttribute('role', 'group');
  filters.setAttribute('aria-label', '篩選判定結果');
  const labels = { all: '全部', ...verdicts };
  if (all.risk.length) labels.risk = '有風險';
  if (all.combined.length) labels.combined = '多欄位';
  const buttons = Object.entries(labels).map(([key, label]) => {
    const b = button('filter ds-option', label, () => select(key));
    b.append(el('span'));
    if (key === 'risk') b.prepend(icon('warn'));
    filters.append(b);
    return { key, b };
  });
  return { filters, buttons };
}

export function renderPaths(report, sourceButton) {
  const paths = report.paths;
  const all = groupPaths(paths, '');
  const first = all.risk[0] || paths[0];
  const expanded = new Set(first ? [first] : []);
  let active = 'all';
  const search = el('input');
  search.type = 'search';
  search.id = 'path-query';
  search.placeholder = '搜尋服務、操作、欄位或版本';
  search.setAttribute('aria-label', '搜尋影響路徑');
  const list = el('div');
  list.id = 'paths';
  const nav = el('nav', 'page-nav');
  nav.setAttribute('aria-label', '影響路徑分頁');
  const expand = button('quiet', '', () => {
    const open = expand.getAttribute('aria-expanded') !== 'true';
    for (const card of list.querySelectorAll('details')) card.open = open;
    updateExpand();
  });
  expand.id = 'expand';
  const { filters, buttons } = pathFilters(all, key => {
    active = key;
    refresh();
  });
  const reset = button('link', '清除篩選', () => {
    search.value = '';
    active = 'all';
    refresh();
    search.focus();
  });
  const result = el('span', 'hint');
  result.setAttribute('role', 'status');
  const header = el('div', 'path-tools',
    el('div', 'ds-toolbar', filters,
      el('div', 'ds-toolbar-end', result, reset, el('label', 'path-search', icon('search'), search), expand)),
    nav);
  $('path-browser').replaceChildren(header, list);
  let lastTerm = '';
  let groups = all;
  search.oninput = refresh;
  refresh();

  // Summary counts cover the entire report, independent of the current search.
  return key => {
    search.value = '';
    active = key;
    refresh();
    header.scrollIntoView({ block: 'start' });
    const target = buttons.find(item => item.key === key).b;
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  };

  function updateExpand() {
    expand.hidden = !list.querySelector('details');
    const open = !expand.hidden && !list.querySelector('details:not([open])');
    expand.setAttribute('aria-expanded', open);
    expand.textContent = (nav.hidden ? '全部' : '本頁') + (open ? '收合' : '展開');
  }

  function refresh() {
    const term = search.value.trim().toLowerCase();
    if (term !== lastTerm) {
      groups = term ? groupPaths(paths, term) : all;
      lastTerm = term;
    }
    reset.hidden = active === 'all' && !search.value;
    for (const { key, b } of buttons) {
      b.setAttribute('aria-pressed', key === active);
      b.lastElementChild.textContent = groups[key].length;
    }
    result.textContent = groups[active].length + ' 條';
    const empty = el('div', 'ds-empty', paths.length ? '沒有符合條件的路徑。' : '此案沒有可列出的路徑。');
    pagedList(list, nav, groups[active],
      path => pathCard(path, report.request.changes, expanded, sourceButton, updateExpand),
      { empty, onPage: showPage });
  }

  function showPage() {
    updateExpand();
    // Paging from the sticky toolbar can leave the first result above the viewport.
    if (list.getBoundingClientRect().top < header.getBoundingClientRect().bottom) {
      list.scrollIntoView({ block: 'start' });
    }
  }
}
