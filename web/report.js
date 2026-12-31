import { $, request, button, copyText, date, el, error, getState, icon, initTabs, reason, renderGaps, setState } from './ui.js';
import { say, setAttr, setText, t } from './i18n.js';
import { modes, verdicts } from './terms.js';
import { renderPaths } from './paths.js';
import { sameResult } from './report-result.js';
import { changeLabel, reportText } from './report-text.js';

const aiStates = [
  'off', 'queued', 'running', 'ready', 'failed', 'uncertain', 'canceled', 'invalid', 'restricted', 'no_evidence', 'rejected'
];
const aiTones = {
  queued: 'info', running: 'info', ready: 'success', failed: 'danger', invalid: 'danger',
  uncertain: 'warning', restricted: 'warning', no_evidence: 'warning', rejected: 'warning'
};
// The tab title names the open operation, if any.
const setTitle = operation => setText(document.querySelector('title'),
  () => (operation ? operation + ' · ' : '') + t('shell.page.impact.title'));
const selectTab = initTabs($('report-tabs'));
let currentReport, shownID, reportTag, pollTimer, reportEpoch = 0;

// The submitted snapshot stays independent of the editable case and the live catalog.
function snapshot(report) {
  const req = report.request;
  const changes = (req.changes || []).map((c, index) => {
    const item = el('li', '', el('strong', '', () => '#' + (index + 1) + ' ' + changeLabel(c)));
    if (c.before || c.after) item.append(el('div', 'preserve', (c.before || '—') + ' → ' + (c.after || '—')));
    if (c.example) item.append(el('div', 'hint preserve', () => t('report.example', { text: c.example })));
    return item;
  });
  $('report-case').replaceChildren(
    el('strong', 'mono', req.operation), el('span', 'ds-status', () => t('report.changeCount', { count: changes.length })),
    report.ai?.status === 'off' ? el('span', 'ds-status', () => t('report.aiOff')) : '',
    el('span', 'hint', req.environment, ' · ', () => date(report.created)));
  const facts = [
    [() => t('report.version'), el('code', '', req.version)],
    [() => t('report.at'), () => (req.at ? date(req.at) : t('report.atCreation'))],
    [() => t('report.id'), el('code', '', report.id)]
  ];
  if (Object.keys(req.versions || {}).length) facts.push([() => t('report.pins'), el('code', '', JSON.stringify(req.versions))]);
  $('snapshot').replaceChildren(
    el('dl', 'ds-facts', ...facts.flatMap(([term, value]) => [el('dt', '', term), el('dd', '', value)])),
    el('ol', '', ...changes));
}

function renderStats(stats, showVerdict) {
  const images = {
    services: 'server', apis: 'code', features: 'screen', affected: 'affected', unknown: 'unknown', excluded: 'excluded'
  };
  $('stats').replaceChildren(...Object.entries(images).map(([key, image]) => {
    const title = el('span', '', icon(image), () => verdicts[key] || t('report.stats.' + key));
    const total = stats[key] ?? 0;
    const count = el('strong', '', total);
    if (!Object.hasOwn(verdicts, key) || !total) return el('div', key, title, count);
    const action = button(key, title, () => showVerdict(key));
    action.append(count);
    setAttr(action, 'aria-label', () => t('report.stats.show.' + key, { count: total }));
    action.setAttribute('aria-controls', 'path-browser');
    return action;
  }));
}

function sourceLocation(source) {
  return [source.file, source.line].filter(Boolean).join(':') || source.symbol || source.id;
}

function sourceButton(id, full = false) {
  const source = evidenceById.get(id);
  if (!source) return el('span', 'hint', () => t('report.evidence.missing', { id }));
  const location = sourceLocation(source);
  const link = button('source-link', full ? location : () => t('report.evidence.name', { id }), () => showEvidence(id));
  for (const name of ['title', 'aria-label']) {
    setAttr(link, name, () => t('report.evidence.open', { id, place: location }));
  }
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
  setText($('source'), () => t('report.evidence.checking'));
  dialog.showModal();
  try {
    const { data } = await request('reports/' + encodeURIComponent(reportID),
      { etag: reportTag, signal: controller.signal });
    if (epoch !== reportEpoch || controller.signal.aborted || !dialog.open) return;
    // A 304 is issued only after the server rechecks all pinned evidence.
    const source = data ? data.evidence.find(item => item.id === id) : evidenceById.get(id);
    if (!source) {
      unavailable(reportID, () => t('report.evidence.gone'));
      return;
    }
    $('source').replaceChildren(
      el('strong', 'mono', sourceLocation(source)),
      el('div', 'hint mono', source.symbol),
      el('div', 'hint', () => t('report.evidence.name', { id }), ' · ', source.service, ' · ', source.version),
      el('pre', '', el('code', '', source.excerpt || (() => t('report.evidence.noExcerpt')))));
  } catch (err) {
    if (epoch !== reportEpoch || controller.signal.aborted) return;
    if (denied(err)) unavailable(reportID, reason(err));
    else setText($('source'), () => t('report.evidence.failed'));
  }
}

function renderAI(report) {
  const ai = report.ai || { status: 'off' };
  const waiting = ['queued', 'running'].includes(ai.status);
  const box = $('ai');
  const off = ai.status === 'off';
  const code = aiStates.includes(ai.status) ? ai.status : 'other';
  const status = () => t('report.ai.' + code);
  const badge = el('span', 'ds-status', status);
  badge.dataset.tone = aiTones[ai.status] || '';
  box.replaceChildren(el('div', 'row', badge,
    el('span', 'hint', report.request.mode === 'off' ? '' : () => modes[report.request.mode])));
  // The panel may be hidden, so its status is announced and shown on the tab.
  const announcement = off ? '' : () => t('report.ai.announce', { status: status() });
  if ($('ai-status').textContent !== say(announcement)) setText($('ai-status'), announcement);
  setText($('ai-state'), status);
  if (off && $('ai-tab').getAttribute('aria-selected') === 'true') selectTab($('paths-tab'));
  $('ai-tab').hidden = off;
  if (off) return;
  if (waiting) {
    box.append(el('p', 'hint', () => t('report.ai.waiting')));
    return;
  }
  if (ai.explanation) box.append(el('p', 'preserve', ai.explanation));
  if (ai.status !== 'ready') {
    box.append(el('p', 'hint', () => t('report.ai.none')));
    return;
  }
  if (ai.verification?.length) {
    box.append(el('strong', '', () => t('report.ai.verify')), el('ol', '', ...ai.verification.map(s => el('li', '', s))));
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
        unavailable(id, reason(err));
        return;
      }
      error('poll-error', () => t('report.ai.pollFailed', { reason: say(reason(err)) }));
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
  setTitle();
  for (const id of ['report-case', 'snapshot', 'stats', 'gaps', 'ai', 'path-browser', 'source']) $(id).replaceChildren();
  error('report-error');
}

function unavailable(id, message) {
  stopPolling();
  clearReport();
  setState('failed');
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
  setTitle(data.request.operation);
  setState('done');
  snapshot(data);
  renderGaps($('gaps'), data);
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
  setState(id ? 'loading' : 'idle');
  if (!id) return;
  try {
    const { data, etag } = await request('reports/' + encodeURIComponent(id));
    if (epoch === reportEpoch) {
      displayReport(data, epoch, etag);
      setState('saved');
    }
  } catch (err) {
    if (epoch === reportEpoch) unavailable(id, reason(err));
  }
  if (epoch === reportEpoch) $('report-title').scrollIntoView({ block: 'start' });
}

$('copy').onclick = () => copyText(location.href, () => t('report.linkCopied'));
$('copy-text').onclick = () => copyText(reportText(currentReport), () => t('report.textCopied'));
export const currentRequest = () => currentReport.request;

export async function submitReport(body) {
  const epoch = stopPolling();
  const state = getState();
  setState('running');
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
      error('case-error', reason(err));
      schedulePoll(epoch);
    }
  }
}

export function restoreLocation() {
  openReport(new URLSearchParams(location.search).get('report'));
}
window.addEventListener('popstate', restoreLocation);
