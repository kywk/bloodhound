import { server, t } from './i18n.js';
import { directions, kinds, reasonOf, riskOf, verdicts } from './terms.js';

export function changeLabel(change) {
  return [kinds[change.kind], directions[change.direction], change.field].filter(Boolean).join(' · ');
}

// One entry per endpoint. Several paths can reach the same consumer.
function endpoints(paths) {
  const groups = new Map();
  for (const path of paths) {
    const end = path.hops.at(-1);
    const label = t('report.summary.end', end);
    if (!groups.has(label)) groups.set(label, { reasons: new Set(), risks: new Set() });
    const group = groups.get(label);
    group.reasons.add(reasonOf(path));
    if (path.risk) group.risks.add(riskOf(path));
  }
  return [...groups].flatMap(([label, { reasons, risks }]) => [
    t('report.summary.finding', { end: label, reasons: [...reasons].join(t('report.summary.join')) }),
    ...[...risks].map(risk => t('report.summary.risk', { risk }))
  ]);
}

// A report link only opens for its author, so notices need the findings as
// text. Source excerpts stay in the report.
export function reportText(report) {
  const { request: req, stats, paths, gaps, gapCodes } = report;
  const lines = [
    t('report.summary.title', req), '',
    t('report.summary.scope', { ...req, id: report.id }), '',
    t('report.summary.changes'),
    ...req.changes.map((change, i) => {
      const label = (i + 1) + '. ' + changeLabel(change);
      if (!change.before && !change.after) return label;
      const blank = t('report.summary.blank');
      return t('report.summary.change', { label, before: change.before || blank, after: change.after || blank });
    }), '',
    t('report.summary.reach'),
    t('report.summary.counts', {
      ...stats,
      services: t('report.summary.services', { count: stats.services }),
      apis: t('report.summary.apis', { count: stats.apis }),
      features: t('report.summary.features', { count: stats.features })
    })
  ];
  for (const key of ['affected', 'unknown']) {
    const found = endpoints(paths.filter(path => path.status === key));
    if (found.length) lines.push('', '## ' + verdicts[key], ...found);
  }
  if (gaps?.length) lines.push('', t('report.summary.gaps'), ...gaps.map((gap, i) => '- ' + server(gapCodes?.[i], gap)));
  if (stats.unknown || gaps?.length) lines.push('', t('report.summary.caveat'));
  return lines.join('\n');
}
