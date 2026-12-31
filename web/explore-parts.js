import { copyText, button, el, icon } from './ui.js';
import { setAttr, t } from './i18n.js';

// Presentational pieces of the explorer. They depend only on their arguments.
const protocols = { http: 'HTTP', sap: 'SAP RFC', get ui() { return t('common.feature'); } };
const methodKinds = ['method', 'function', 'component', 'file'];

export const versionTag = op => el('span', 'mono hint version', op.version.length > 16 ? op.version.slice(0, 10) + '…' : op.version);
export const protocolTag = op => el('span', 'ds-status', () => protocols[op.protocol] || op.protocol, op.module ? ' · ' + op.module : '');
const place = site => site.file + (site.line ? ':' + site.line : '') + (site.symbol ? ' ' + site.symbol : '');

export function tableRow(body, ...cells) {
  const headings = body.closest('table').tHead.rows[0].cells;
  cells.forEach((cell, i) => { setAttr(cell, 'data-label', () => headings[i].textContent); });
  return el('tr', '', ...cells);
}

export function identity(item) {
  const image = item.operations ? 'server' : item.protocol === 'ui' ? 'screen' : item.protocol === 'sap' ? 'box' : 'code';
  const kind = methodKinds.includes(item.kind) ? item.kind : 'method';
  const about = () => (item.internal ? t('explore.detail.inService', { service: item.service, kind: t('explore.method.' + kind) })
    : item.operations ? t('explore.level.operations', { count: item.operations.length })
    : item.service + ' · ' + (protocols[item.protocol] || item.protocol) + (item.module ? ' · ' + item.module : ''));
  return el('div', 'identity', el('span', 'badge', icon(image)),
    el('div', '', el('p', 'detail-name' + (item.operations ? '' : ' mono'), item.name), el('p', 'hint', about)));
}

export function copyField(name, value) {
  const copy = button('tool', icon('copy'), () => copyText(value, () => t('explore.field.' + name + '.copied')));
  setAttr(copy, 'aria-label', () => t('explore.field.' + name + '.copy'));
  return el('div', 'field', el('span', 'hint', () => t('explore.field.' + name)), el('div', 'value', el('code', 'mono', value), copy));
}

export const basisTag = basis => el('span', 'basis ' + basis, () => t('explore.basis.' + basis));

export function sites(link) {
  if (!link.sites.length) return el('span', 'hint', () => t('explore.sites.none'));
  const rest = link.siteCount - link.sites.length;
  return el('details', 'sites', el('summary', '', () => t('explore.sites.count', { count: link.siteCount })),
    el('ul', 'mono', ...link.sites.map(site => el('li', '', place(site))),
      rest > 0 ? el('li', 'hint', () => t('explore.sites.rest', { count: rest })) : null));
}

export function facts(entries) {
  return el('dl', 'ds-facts', ...entries.flatMap(([term, value]) => [el('dt', '', term), el('dd', '', value)]));
}

export function listText({ title, scope, summary, links, caveat }) {
  const name = item => (item.operations || item.internal ? item.name : item.service + ' ' + item.name + ' @ ' + item.version);
  return [t('explore.listing.title', { title, scope }), summary,
    ...links.map(link => t(link.sites?.length ? 'explore.listing.linkSites' : 'explore.listing.link', {
      caller: name(link.caller), callee: name(link.callee), basis: t('explore.basis.' + link.basis),
      places: link.sites?.map(place).join(t('explore.listing.join'))
    })),
    caveat].join('\n');
}
