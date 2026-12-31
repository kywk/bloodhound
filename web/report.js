import { $, request, button, copyText, date, el, error, icon, initTabs, renderGaps, setState } from './ui.js';
import { modes, verdicts } from './terms.js';
import { renderPaths } from './paths.js';
import { sameResult } from './report-result.js';
import { changeLabel, reportText } from './report-text.js';

const aiStates = {
  off: '已停用', queued: '排隊中', running: '判讀中', ready: '判讀完成',
  failed: '判讀失敗', uncertain: '受理狀態不明', canceled: '已取消', invalid: '結果無效',
  restricted: '授權或設定已變更', no_evidence: '缺少可引用證據', rejected: 'Agent 已拒絕'
};
const aiTones = {
  queued: 'info', running: 'info', ready: 'success', failed: 'danger', invalid: 'danger',
  uncertain: 'warning', restricted: 'warning', no_evidence: 'warning', rejected: 'warning'
};
const pageTitle = document.title;
const selectTab = initTabs($('report-tabs'));
let currentReport, shownID, reportTag, pollTimer, reportEpoch = 0;

// The submitted snapshot stays independent of the editable case and the live catalog.
function snapshot(report) {
  const req = report.request;
  const changes = (req.changes || []).map((c, index) => {
    const item = el('li', '', el('strong', '', '#' + (index + 1) + ' ' + changeLabel(c)));
    if (c.before || c.after) item.append(el('div', 'preserve', (c.before || '—') + ' → ' + (c.after || '—')));
    if (c.example) item.append(el('div', 'hint preserve', '範例　' + c.example));
    return item;
  });
  $('report-case').replaceChildren(
    el('strong', 'mono', req.operation), el('span', 'ds-status', changes.length + ' 筆變更'),
    report.ai?.status === 'off' ? el('span', 'ds-status', 'AI 已停用') : '',
    el('span', 'hint', req.environment, ' · ', date(report.created)));
  const facts = [
    ['操作版本', el('code', '', req.version)],
    ['部署時間', req.at ? date(req.at) : '建案時'],
    ['報告編號', el('code', '', report.id)]
  ];
  if (Object.keys(req.versions || {}).length) facts.push(['固定版本', el('code', '', JSON.stringify(req.versions))]);
  $('snapshot').replaceChildren(
    el('dl', 'ds-facts', ...facts.flatMap(([term, value]) => [el('dt', '', term), el('dd', '', value)])),
    el('ol', '', ...changes));
}

function renderStats(stats, showVerdict) {
  const labels = {
    services: ['服務', 'server'], apis: ['API', 'code'], features: ['前端功能', 'screen'],
    affected: [verdicts.affected, 'affected'], unknown: [verdicts.unknown, 'unknown'],
    excluded: [verdicts.excluded, 'excluded']
  };
  $('stats').replaceChildren(...Object.entries(labels).map(([key, [label, image]]) => {
    const title = el('span', '', icon(image), label);
    const total = stats[key] ?? 0;
    const count = el('strong', '', total);
    if (!Object.hasOwn(verdicts, key) || !total) return el('div', key, title, count);
    const action = button(key, title, () => showVerdict(key));
    action.append(count);
    action.setAttribute('aria-label', '查看' + label + '的 ' + total + ' 條路徑');
    action.setAttribute('aria-controls', 'path-browser');
    return action;
  }));
}

function sourceLocation(source) {
  return [source.file, source.line].filter(Boolean).join(':') || source.symbol || source.id;
}

function sourceButton(id, full = false) {
  const source = evidenceById.get(id);
  if (!source) return el('span', 'hint', '證據無法取得 · ', id);
  const location = sourceLocation(source);
  const link = button('source-link', full ? location : '證據 ' + id, () => showEvidence(id));
  link.title = '查看證據 ' + id + ' · ' + location;
  link.setAttribute('aria-label', link.title);
  link.prepend(icon('code'));
  return link;
}

const denied = err => [401, 403, 404, 410].includes(err.status);

async function showEvidence(id) {
  const epoch = reportEpoch;
  const reportID = currentReport.id;
  const controller = new AbortController();
  const dialog = $('evidence');
  dialog.addEventListener('close', () => {
    controller.abort();
    $('source').replaceChildren();
  }, { once: true });
  $('source').textContent = '正在核對證據讀權…';
  dialog.showModal();
  try {
    const { data } = await request('reports/' + encodeURIComponent(reportID),
      { etag: reportTag, signal: controller.signal });
    if (epoch !== reportEpoch || controller.signal.aborted || !dialog.open) return;
    // A 304 is issued only after the server rechecks all pinned evidence.
    const source = data ? data.evidence.find(item => item.id === id) : evidenceById.get(id);
    if (!source) {
      unavailable(reportID, '證據已無法取得');
      return;
    }
    $('source').replaceChildren(
      el('strong', 'mono', sourceLocation(source)),
      el('div', 'hint mono', source.symbol),
      el('div', 'hint', '證據 ', id, ' · ', source.service, ' · ', source.version),
      el('pre', '', el('code', '', source.excerpt || '此證據未提供程式碼節錄。')));
  } catch (err) {
    if (epoch !== reportEpoch || controller.signal.aborted) return;
    if (denied(err)) unavailable(reportID, err.message);
    else $('source').textContent = '證據讀權核對失敗，請關閉後重試。';
  }
}

function renderAI(report) {
  const ai = report.ai || { status: 'off' };
  const waiting = ['queued', 'running'].includes(ai.status);
  const box = $('ai');
  const off = ai.status === 'off';
  const status = aiStates[ai.status] || '未知狀態';
  const badge = el('span', 'ds-status', status);
  badge.dataset.tone = aiTones[ai.status] || '';
  box.replaceChildren(el('div', 'row', badge,
    el('span', 'hint', report.request.mode === 'off' ? '' : modes[report.request.mode])));
  // The panel may be hidden, so its status is announced and shown on the tab.
  const announcement = off ? '' : 'AI 判讀：' + status;
  if ($('ai-status').textContent !== announcement) $('ai-status').textContent = announcement;
  $('ai-state').textContent = status;
  if (off && $('ai-tab').getAttribute('aria-selected') === 'true') selectTab($('paths-tab'));
  $('ai-tab').hidden = off;
  if (off) return;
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
      const { data, etag } = await request('reports/' + encodeURIComponent(id), { etag: reportTag });
      if (epoch !== reportEpoch) return;
      error('poll-error');
      if (!data) {
        schedulePoll(epoch, Math.min(10000, delay * 2));
        return;
      }
      updateReport(data, epoch, etag);
    } catch (err) {
      if (epoch !== reportEpoch) return;
      if (denied(err)) {
        unavailable(id, err.message);
        return;
      }
      error('poll-error', '暫時無法更新判讀，稍後會自動重試。' + err.message);
      schedulePoll(epoch, Math.min(30000, delay * 2));
    }
  }, delay);
}

// Updated access can change visible evidence. Rebuild only when the result
// changes so an AI status update preserves filters, paging and expanded paths.
function updateReport(data, epoch, etag) {
  if (!sameResult(currentReport, data)) {
    displayReport(data, epoch, etag);
    return;
  }
  reportTag = etag;
  currentReport = data;
  renderAI(data);
  schedulePoll(epoch);
}

function clearReport() {
  if ($('evidence').open) $('evidence').close();
  evidenceById.clear();
  currentReport = null;
  reportTag = null;
  $('report-actions').hidden = $('report').hidden = true;
  document.title = pageTitle;
  for (const id of ['report-case', 'snapshot', 'stats', 'gaps', 'ai', 'path-browser', 'source']) $(id).replaceChildren();
  error('report-error');
}

function unavailable(id, message) {
  stopPolling();
  clearReport();
  setState('讀取失敗');
  error('report-error', message, () => openReport(id));
  $('report-title').scrollIntoView({ block: 'start' });
}

function displayReport(data, epoch, etag) {
  clearReport();
  reportTag = etag;
  currentReport = data;
  for (const item of data.evidence || []) evidenceById.set(item.id, item);
  $('intro').hidden = true;
  $('report-actions').hidden = $('report').hidden = false;
  document.title = data.request.operation + ' · ' + pageTitle;
  setState('分析完成');
  snapshot(data);
  renderGaps($('gaps'), data.gaps);
  renderAI(data);
  // A poll that replaces this report keeps the reader on the same tab.
  if (data.id !== shownID) selectTab($('paths-tab'));
  shownID = data.id;
  $('path-count').textContent = data.paths.length;
  const showVerdict = renderPaths(data, sourceButton);
  renderStats(data.stats, key => {
    selectTab($('paths-tab'));
    showVerdict(key);
  });
  schedulePoll(epoch);
}

async function openReport(id) {
  const epoch = stopPolling();
  clearReport();
  $('intro').hidden = !!id;
  setState(id ? '讀取中…' : '尚未分析');
  if (!id) return;
  try {
    const { data, etag } = await request('reports/' + encodeURIComponent(id));
    if (epoch === reportEpoch) {
      displayReport(data, epoch, etag);
      setState('已儲存報告');
    }
  } catch (err) {
    if (epoch === reportEpoch) unavailable(id, err.message);
  }
  if (epoch === reportEpoch) $('report-title').scrollIntoView({ block: 'start' });
}

$('copy').onclick = () => copyText(location.href, '已複製報告連結');
$('copy-text').onclick = () => copyText(reportText(currentReport), '已複製報告摘要');
export const currentRequest = () => currentReport.request;

export async function submitReport(body) {
  const epoch = stopPolling();
  const state = $('state').textContent;
  setState('分析中…');
  error('case-error');
  try {
    const { data, etag } = await request('reports', { body });
    if (epoch !== reportEpoch) return;
    history.pushState(null, '', '/?' + new URLSearchParams({ report: data.id }));
    displayReport(data, epoch, etag);
    $('report-title').focus({ preventScroll: true });
    $('report-title').scrollIntoView({ block: 'start' });
  } catch (err) {
    if (epoch === reportEpoch) {
      setState(state);
      error('case-error', err.message);
      schedulePoll(epoch);
    }
  }
}

export function restoreLocation() {
  openReport(new URLSearchParams(location.search).get('report'));
}
window.addEventListener('popstate', restoreLocation);
