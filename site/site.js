import { EXPLORE_GRAPH, SCENARIOS, VERDICTS } from './demo-data.js';

const $ = id => document.getElementById(id);

let toastTimer;
function showToast(message) {
  const el = $('toast');
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2800);
}

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(`已複製${label}`);
  } catch {
    showToast('瀏覽器不支援自動複製，請手動選取文字');
  }
}

/* Responsive Topbar Navigation (DESIGN.md 960px breakpoint) */
const navToggle = $('nav-toggle');
const siteNav = $('site-nav');
const narrow = matchMedia('(max-width: 960px)');

function syncNav() {
  const isNarrow = narrow.matches;
  siteNav.hidden = isNarrow;
  navToggle.setAttribute('aria-expanded', 'false');
}
syncNav();
narrow.addEventListener('change', syncNav);

navToggle.addEventListener('click', () => {
  const expanded = navToggle.getAttribute('aria-expanded') === 'true';
  navToggle.setAttribute('aria-expanded', String(!expanded));
  siteNav.hidden = expanded;
  if (!expanded) siteNav.querySelector('a')?.focus();
});

siteNav.addEventListener('click', event => {
  if (narrow.matches && event.target.closest('a')) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
  }
});

document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && narrow.matches && !siteNav.hidden) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
    navToggle.focus();
  }
});

document.addEventListener('click', event => {
  if (narrow.matches && !siteNav.hidden && !navToggle.contains(event.target) && !siteNav.contains(event.target)) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
  }
});

/* Evidence Dialog */
const evidenceDialog = $('evidence-dialog');
const evidenceBody = $('evidence-body');
$('evidence-close').addEventListener('click', () => evidenceDialog.close());
evidenceDialog.addEventListener('click', event => {
  if (event.target === evidenceDialog) evidenceDialog.close();
});

function openEvidence(hop) {
  $('evidence-title').textContent = `來源證據 · ${hop.file}`;
  evidenceBody.innerHTML = '';

  const meta = document.createElement('div');
  meta.className = 'evidence-meta';
  meta.innerHTML = `
    <span class="protocol">${hop.service}</span>
    <span class="mono">${hop.op}@${hop.version}</span>
    <span class="field">${hop.field}</span>`;

  const desc = document.createElement('p');
  desc.textContent = hop.use;

  const pre = document.createElement('pre');
  const code = document.createElement('code');
  code.textContent = (hop.context || [hop.excerpt]).join('\n');
  pre.append(code);

  const note = document.createElement('p');
  note.className = 'hint';
  note.textContent = '正式站點於每次開啟來源時皆會重新驗證使用者對該快照的讀權。';

  evidenceBody.append(meta, desc, pre, note);
  evidenceDialog.showModal();
}

/* Interactive Workbench */
let currentScenarioKey = 'tax';
let activeFilter = 'all';
let searchQuery = '';
let allExpanded = false;

function iconSvg(name) {
  return `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
}

function renderScenarioSwitcher() {
  const container = $('scenario-switcher');
  container.innerHTML = '';
  for (const scenario of Object.values(SCENARIOS)) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'example';
    btn.setAttribute('aria-pressed', String(scenario.id === currentScenarioKey));
    btn.innerHTML = `
      <span class="icon-badge">${iconSvg(scenario.icon)}</span>
      <span><strong>${scenario.title}</strong><span class="hint">${scenario.subtitle}</span></span>`;
    btn.addEventListener('click', () => selectScenario(scenario.id, true));
    container.append(btn);
  }
}

function renderCasePanel(scenario) {
  $('wb-env').textContent = scenario.environment;
  const op = scenario.operation;
  $('wb-op').innerHTML = `
    <div class="fake-op-meta">
      <span class="protocol">${op.protocol}</span>
      <span>${op.service}${op.module ? ` · ${op.module}` : ''}</span>
      <span class="mono">@${op.version}</span>
    </div>
    <strong class="mono">${op.name}</strong>`;

  $('wb-change-count').textContent = String(scenario.changes.length);
  const changesEl = $('wb-changes');
  changesEl.innerHTML = '';
  for (const ch of scenario.changes) {
    const card = document.createElement('div');
    card.className = 'change-card';
    card.innerHTML = `
      <div class="row">
        <span class="change-num">變更 ${ch.num}</span>
        <span class="hint">${ch.kind} · ${ch.direction}</span>
      </div>
      <div><code class="field">${ch.field}</code><span class="hint mono">${ch.type}</span></div>
      <div class="change-rule"><span>${ch.before}</span><span class="arrow">→</span><strong>${ch.after}</strong></div>`;
    changesEl.append(card);
  }
}

function renderStats(scenario) {
  const s = scenario.stats;
  const statsEl = $('wb-stats');
  statsEl.innerHTML = '';

  const staticItems = [
    ['服務', s.services],
    ['API', s.apis],
    ['前端功能', s.screens]
  ];
  for (const [label, val] of staticItems) {
    const div = document.createElement('div');
    div.innerHTML = `<span>${label}</span><strong>${val}</strong>`;
    statsEl.append(div);
  }

  const verdictItems = [
    ['affected', '有影響', s.affected],
    ['unknown', '待確認', s.unknown],
    ['excluded', '已排除', s.excluded]
  ];
  for (const [key, label, val] of verdictItems) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = key;
    btn.title = `篩選「${label}」路徑`;
    btn.innerHTML = `<span>${iconSvg(VERDICTS[key].icon)}${label}</span><strong>${val}</strong>`;
    btn.addEventListener('click', () => {
      searchQuery = '';
      $('wb-search').value = '';
      activeFilter = key;
      renderFilters(scenario);
      renderPaths(scenario);
    });
    statsEl.append(btn);
  }
}

function renderFilters(scenario) {
  const paths = scenario.paths;
  const counts = {
    all: paths.length,
    affected: paths.filter(p => p.verdict === 'affected').length,
    unknown: paths.filter(p => p.verdict === 'unknown').length,
    excluded: paths.filter(p => p.verdict === 'excluded').length,
    risk: paths.filter(p => Boolean(p.risk)).length,
    multi: paths.filter(p => Boolean(p.multiField)).length
  };

  const defs = [
    ['all', '全部', counts.all],
    ['affected', '有影響', counts.affected],
    ['unknown', '待確認', counts.unknown],
    ['excluded', '已排除', counts.excluded]
  ];
  if (counts.risk > 0) defs.push(['risk', '有風險', counts.risk]);
  if (counts.multi > 0) defs.push(['multi', '多欄位', counts.multi]);

  const filtersEl = $('wb-filters');
  filtersEl.innerHTML = '';
  for (const [key, label, count] of defs) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'filter';
    btn.setAttribute('aria-pressed', String(activeFilter === key));
    btn.innerHTML = `${label} <span>${count}</span>`;
    btn.addEventListener('click', () => {
      activeFilter = key;
      renderFilters(scenario);
      renderPaths(scenario);
    });
    filtersEl.append(btn);
  }
}

function matchesSearch(path, q) {
  if (!q) return true;
  const needle = q.toLowerCase();
  const hay = [
    path.endpoint,
    path.reason,
    path.risk || '',
    ...path.route,
    ...path.changeRefs,
    ...path.hops.map(h => `${h.service} ${h.op} ${h.version} ${h.field} ${h.file}`)
  ].join(' ').toLowerCase();
  return hay.includes(needle);
}

function renderPaths(scenario) {
  const filtered = scenario.paths.filter(p => {
    if (activeFilter === 'risk' && !p.risk) return false;
    if (activeFilter === 'multi' && !p.multiField) return false;
    if (['affected', 'unknown', 'excluded'].includes(activeFilter) && p.verdict !== activeFilter) return false;
    return matchesSearch(p, searchQuery);
  });

  $('wb-path-count').textContent = `顯示 ${filtered.length} / ${scenario.paths.length} 條範例路徑`;
  const listEl = $('wb-paths');
  listEl.innerHTML = '';

  if (!filtered.length) {
    const empty = document.createElement('div');
    empty.className = 'empty panel';
    empty.innerHTML = `<p>沒有符合條件的路徑。</p>`;
    listEl.append(empty);
    return;
  }

  for (const item of filtered) {
    const details = document.createElement('details');
    details.className = 'path panel';
    if (allExpanded || item.defaultOpen) details.open = true;

    const v = VERDICTS[item.verdict];
    const routeHtml = item.route
      .map((step, idx) => `${idx ? '<span class="arrow">→</span>' : ''}<span>${step}</span>`)
      .join('');
    const refsHtml = item.changeRefs.map(r => `<span class="change-ref">${r}</span>`).join('');
    const riskHtml = item.risk
      ? `<div class="risk">${iconSvg('warn')}<span>${item.risk}</span></div>`
      : '';

    const summary = document.createElement('summary');
    summary.innerHTML = `
      <div class="path-top">
        <span class="status ${item.verdict}">${iconSvg(v.icon)}${v.label}</span>
        <span class="route">${routeHtml}</span>
        <span class="hint">${item.hopsCount} 跳</span>
      </div>
      <div class="change-refs">
        ${refsHtml}
        <span class="endpoint">${item.endpoint}</span>
      </div>
      ${riskHtml}
      <p class="reason">${item.reason}</p>`;

    const ol = document.createElement('ol');
    ol.className = 'hops';
    item.hops.forEach((hop, idx) => {
      const li = document.createElement('li');
      li.className = 'hop';

      const num = document.createElement('span');
      num.className = 'hop-number';
      num.textContent = String(idx + 1);

      const content = document.createElement('div');
      content.className = 'hop-content';
      content.innerHTML = `
        <div class="hop-heading">
          <strong>${hop.service}</strong>
          <code>${hop.op}@${hop.version}</code>
        </div>
        <p><span class="field">${hop.field}</span>${hop.use}</p>`;

      const srcBtn = document.createElement('button');
      srcBtn.type = 'button';
      srcBtn.className = 'source-link';
      srcBtn.textContent = `檢視來源證據：${hop.file} — ${hop.excerpt}`;
      srcBtn.addEventListener('click', () => openEvidence(hop));

      content.append(srcBtn);
      li.append(num, content);
      ol.append(li);
    });

    details.append(summary, ol);
    listEl.append(details);
  }
}

function selectScenario(key, announce = false) {
  currentScenarioKey = key;
  activeFilter = 'all';
  searchQuery = '';
  allExpanded = false;
  $('wb-search').value = '';
  $('wb-expand-all').textContent = '全部展開';

  const scenario = SCENARIOS[key];
  renderScenarioSwitcher();
  renderCasePanel(scenario);
  renderStats(scenario);
  renderFilters(scenario);
  renderPaths(scenario);

  if (announce) {
    showToast(`已套用合成案例「${scenario.title}」`);
  }
}

$('wb-search').addEventListener('input', event => {
  searchQuery = event.target.value.trim();
  renderPaths(SCENARIOS[currentScenarioKey]);
});

$('wb-expand-all').addEventListener('click', () => {
  allExpanded = !allExpanded;
  $('wb-expand-all').textContent = allExpanded ? '全部收合' : '全部展開';
  renderPaths(SCENARIOS[currentScenarioKey]);
});

$('wb-copy-summary').addEventListener('click', () => {
  copyText(SCENARIOS[currentScenarioKey].summaryText, '分析摘要');
});

$('wb-run').addEventListener('click', () => {
  const mode = $('wb-mode').value;
  const state = $('wb-state');
  state.textContent = '分析中…';
  setTimeout(() => {
    state.textContent = mode === 'off' ? '分析完成' : '分析完成（固定分析＋AI 判讀預覽）';
    showToast('已完成合成案例重跑');
  }, 240);
});

/* Interactive Dark-Mode Architecture Explorer */
let showInternal = false;
let selectedNodeId = EXPLORE_GRAPH.focusId;

function protocolLabel(protocol) {
  if (protocol === 'sap') return 'SAP RFC';
  if (protocol === 'ui') return '前端功能';
  if (protocol === 'internal') return '內部方法';
  return 'HTTP API';
}

function renderExploreGraph() {
  const svg = $('ex-svg');
  const visibleNodes = EXPLORE_GRAPH.nodes.filter(n => showInternal || !n.internal);
  const nodeMap = new Map(visibleNodes.map(n => [n.id, n]));
  const visibleEdges = EXPLORE_GRAPH.edges.filter(e => {
    if (e.internalOnly && !showInternal) return false;
    if (e.hideWhenInternal && showInternal) return false;
    return nodeMap.has(e.from) && nodeMap.has(e.to);
  });

  $('ex-counts').textContent = showInternal
    ? '9 節點 · 8 關係（實機完整展開 14 / 14）'
    : '8 節點 · 7 關係';

  const ns = 'http://www.w3.org/2000/svg';
  svg.innerHTML = `
    <defs>
      <marker id="arrow-direct" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M0 1 L10 5 L0 9 z" fill="#6980ad"/>
      </marker>
      <marker id="arrow-inferred" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M0 1 L10 5 L0 9 z" fill="#f0b565"/>
      </marker>
    </defs>`;

  for (const edge of visibleEdges) {
    const from = nodeMap.get(edge.from);
    const to = nodeMap.get(edge.to);
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const dist = Math.hypot(dx, dy) || 1;
    const padStart = 24;
    const padEnd = 28;
    const x1 = from.x + (dx / dist) * padStart;
    const y1 = from.y + (dy / dist) * padStart;
    const x2 = to.x - (dx / dist) * padEnd;
    const y2 = to.y - (dy / dist) * padEnd;

    const line = document.createElementNS(ns, 'line');
    line.setAttribute('x1', x1.toFixed(1));
    line.setAttribute('y1', y1.toFixed(1));
    line.setAttribute('x2', x2.toFixed(1));
    line.setAttribute('y2', y2.toFixed(1));
    line.setAttribute('class', `ex-edge ${edge.kind}`);
    line.setAttribute('marker-end', `url(#arrow-${edge.kind})`);
    svg.append(line);
  }

  for (const node of visibleNodes) {
    const g = document.createElementNS(ns, 'g');
    g.setAttribute('transform', `translate(${node.x} ${node.y})`);
    g.setAttribute('class', `ex-node${node.id === selectedNodeId ? ' selected' : ''}`);
    g.setAttribute('tabindex', '0');
    g.setAttribute('role', 'button');
    g.setAttribute('aria-label', `${node.service} ${node.label} ${protocolLabel(node.protocol)}`);

    const halo = document.createElementNS(ns, 'circle');
    halo.setAttribute('r', '26');
    halo.setAttribute('class', 'ex-halo');
    g.append(halo);

    if (node.protocol === 'sap') {
      const poly = document.createElementNS(ns, 'polygon');
      poly.setAttribute('points', '0,-20 20,0 0,20 -20,0');
      poly.setAttribute('fill', node.color);
      poly.setAttribute('stroke', '#060b17');
      poly.setAttribute('stroke-width', '2');
      g.append(poly);
    } else if (node.protocol === 'ui') {
      const rect = document.createElementNS(ns, 'rect');
      rect.setAttribute('x', '-17');
      rect.setAttribute('y', '-17');
      rect.setAttribute('width', '34');
      rect.setAttribute('height', '34');
      rect.setAttribute('rx', '7');
      rect.setAttribute('fill', node.color);
      rect.setAttribute('stroke', '#060b17');
      rect.setAttribute('stroke-width', '2');
      g.append(rect);
    } else {
      const circle = document.createElementNS(ns, 'circle');
      circle.setAttribute('r', node.focus ? '20' : node.internal ? '14' : '17');
      circle.setAttribute('fill', node.color);
      circle.setAttribute('stroke', '#060b17');
      circle.setAttribute('stroke-width', '2');
      g.append(circle);
    }

    const label = document.createElementNS(ns, 'text');
    label.setAttribute('y', '35');
    label.textContent = node.label;

    const sub = document.createElementNS(ns, 'text');
    sub.setAttribute('y', '48');
    sub.setAttribute('class', 'ex-sub');
    sub.textContent = `${node.service}@${node.version}`;

    g.append(label, sub);

    const activate = () => {
      selectedNodeId = node.id;
      renderExploreGraph();
      renderExploreDetail(node);
    };
    g.addEventListener('click', activate);
    g.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        activate();
      }
    });

    svg.append(g);
  }
}

function renderExploreDetail(node) {
  const detail = $('ex-detail');
  detail.innerHTML = `
    <span class="ex-badge">${protocolLabel(node.protocol)}</span>
    <h3 class="mono">${node.label}</h3>
    <div class="ex-meta">
      <span>服務：<strong>${node.service}</strong></span>
      <span>版本：<code class="mono">${node.version}</code></span>
    </div>
    <p class="ex-note">${node.note}</p>
    <div>
      <div class="ex-list-title">呼叫端（Callers · ${node.callers.length}）</div>
      <ul class="ex-list">${node.callers.length ? node.callers.map(c => `<li>· ${c}</li>`).join('') : '<li class="hint">無上游呼叫端</li>'}</ul>
    </div>
    <div>
      <div class="ex-list-title">被呼叫端（Callees · ${node.callees.length}）</div>
      <ul class="ex-list">${node.callees.length ? node.callees.map(c => `<li>· ${c}</li>`).join('') : '<li class="hint">無下游被呼叫端</li>'}</ul>
    </div>`;

  if (node.canAnalyze) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'primary';
    btn.textContent = '帶入此版本建立影響分析';
    btn.addEventListener('click', () => {
      selectScenario(node.canAnalyze, true);
      $('workbench').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    });
    detail.append(btn);
  }
}

$('ex-toggle-internal').addEventListener('click', event => {
  showInternal = !showInternal;
  event.currentTarget.setAttribute('aria-pressed', String(showInternal));
  if (!showInternal && selectedNodeId === 'order-client') {
    selectedNodeId = EXPLORE_GRAPH.focusId;
  }
  const active = EXPLORE_GRAPH.nodes.find(n => n.id === selectedNodeId) || EXPLORE_GRAPH.nodes[0];
  renderExploreGraph();
  renderExploreDetail(active);
});

/* Quick Start Copy */
$('copy-quickstart').addEventListener('click', () => {
  copyText($('qs-code').textContent.trim(), '試跑指令');
});

/* Initial Render */
selectScenario('tax', false);
renderExploreGraph();
renderExploreDetail(EXPLORE_GRAPH.nodes.find(n => n.id === selectedNodeId));
