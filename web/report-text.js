import { addText, t } from './i18n.js';
import text from './text-case.js';
import { directions, kinds, verdicts } from './terms.js';

addText(text);

export function changeLabel(change) {
  return [kinds[change.kind], directions[change.direction], change.field].filter(Boolean).join(' · ');
}

// One entry per endpoint. Several paths can reach the same consumer.
function endpoints(paths) {
  const groups = new Map();
  for (const path of paths) {
    const end = path.hops.at(-1);
    const label = t('summary.end', end);
    if (!groups.has(label)) groups.set(label, { reasons: new Set(), risks: new Set() });
    const group = groups.get(label);
    group.reasons.add(path.reason);
    if (path.risk) group.risks.add(path.risk);
  }
  return [...groups].flatMap(([label, { reasons, risks }]) => [
    t('summary.finding', { end: label, reasons: [...reasons].join(t('summary.join')) }),
    ...[...risks].map(risk => t('summary.risk', { risk }))
  ]);
}

// A report link only opens for its author, so notices need the findings as
// text. Source excerpts stay in the report.
export function reportText(report) {
  const { request: req, stats, paths, gaps } = report;
  const lines = [
    t('summary.title', req), '',
    t('summary.scope', { ...req, id: report.id }), '',
    t('summary.changes'),
    ...req.changes.map((change, i) => {
      const label = (i + 1) + '. ' + changeLabel(change);
      if (!change.before && !change.after) return label;
      const blank = t('summary.blank');
      return t('summary.change', { label, before: change.before || blank, after: change.after || blank });
    }), '',
    t('summary.reach'),
    t('summary.counts', stats)
  ];
  for (const key of ['affected', 'unknown']) {
    const found = endpoints(paths.filter(path => path.status === key));
    if (found.length) lines.push('', '## ' + verdicts[key], ...found);
  }
  if (gaps?.length) lines.push('', t('summary.gaps'), ...gaps.map(gap => '- ' + gap));
  if (stats.unknown || gaps?.length) lines.push('', t('summary.caveat'));
  return lines.join('\n');
}
