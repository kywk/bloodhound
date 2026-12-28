import { directions, kinds, verdicts } from './terms.js';

export function changeLabel(change) {
  return [kinds[change.kind], directions[change.direction], change.field].filter(Boolean).join(' · ');
}

// One entry per endpoint. Several paths can reach the same consumer.
function endpoints(paths) {
  const groups = new Map();
  for (const path of paths) {
    const end = path.hops.at(-1);
    const label = end.service + ' · ' + end.operation + '（' + end.version + '）';
    if (!groups.has(label)) groups.set(label, { reasons: new Set(), risks: new Set() });
    const group = groups.get(label);
    group.reasons.add(path.reason);
    if (path.risk) group.risks.add(path.risk);
  }
  return [...groups].flatMap(([label, { reasons, risks }]) => [
    '- ' + label + '：' + [...reasons].join('；'), ...[...risks].map(risk => '  - 風險：' + risk)
  ]);
}

// A report link only opens for its author, so notices need the findings as
// text. Source excerpts stay in the report.
export function reportText(report) {
  const { request: req, stats, paths, gaps } = report;
  const lines = [
    '# 影響分析 ' + req.operation + '（' + req.version + '）', '',
    '環境 ' + req.environment + '，資料時間 ' + req.at + '，報告編號 ' + report.id, '',
    '## 變更',
    ...req.changes.map((change, i) => (i + 1) + '. ' + changeLabel(change) +
      (change.before || change.after ? '（' + (change.before || '未填') + ' → ' + (change.after || '未填') + '）' : '')), '',
    '## 影響範圍',
    stats.services + ' 個服務、' + stats.apis + ' 支 API、' + stats.features + ' 個前端功能。路徑' +
      Object.entries(verdicts).map(([key, label]) => label + ' ' + stats[key]).join('、') + '。'
  ];
  for (const key of ['affected', 'unknown']) {
    const found = endpoints(paths.filter(path => path.status === key));
    if (found.length) lines.push('', '## ' + verdicts[key], ...found);
  }
  if (gaps?.length) lines.push('', '## 資料缺口', ...gaps.map(gap => '- ' + gap));
  if (stats.unknown || gaps?.length) lines.push('', '待確認與資料缺口不代表沒有影響，請人工查證。');
  return lines.join('\n');
}
