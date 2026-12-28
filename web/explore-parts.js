import { copyText, button, el, icon } from './ui.js';

// Presentational pieces of the explorer. They depend only on their arguments.
const protocols = { http: 'HTTP', sap: 'SAP RFC', ui: '前端功能' };
const bases = { call: '直接呼叫', inferred: '推論', entry: '入口' };
const methodKinds = { method: '方法', function: '函式', component: '元件', file: '檔案' };

export const versionTag = op => el('span', 'mono hint version', op.version.length > 16 ? op.version.slice(0, 10) + '…' : op.version);
export const protocolTag = op => el('span', 'protocol ' + op.protocol, protocols[op.protocol] || op.protocol, op.module ? ' · ' + op.module : '');
const place = site => site.file + (site.line ? ':' + site.line : '') + (site.symbol ? ' ' + site.symbol : '');

export function tableRow(body, ...cells) {
  const headings = body.closest('table').tHead.rows[0].cells;
  cells.forEach((cell, i) => { cell.dataset.label = headings[i].textContent; });
  return el('tr', '', ...cells);
}

export function identity(item) {
  const image = item.operations ? 'server' : item.protocol === 'ui' ? 'screen' : item.protocol === 'sap' ? 'box' : 'code';
  const about = item.internal ? item.service + ' · 內部' + (methodKinds[item.kind] || '方法') : item.operations ? item.operations.length + ' 項操作'
    : item.service + ' · ' + (protocols[item.protocol] || item.protocol) + (item.module ? ' · ' + item.module : '');
  return el('div', 'identity', el('span', 'badge', icon(image)),
    el('div', '', el('p', 'detail-name' + (item.operations ? '' : ' mono'), item.name), el('p', 'hint', about)));
}

export function copyField(label, value) {
  const copy = button('tool', icon('copy'), () => copyText(value, '已複製' + label));
  copy.setAttribute('aria-label', '複製' + label);
  return el('div', 'field', el('span', 'hint', label), el('div', 'value', el('code', 'mono', value), copy));
}

export const basisTag = basis => el('span', 'basis ' + basis, bases[basis]);

export function sites(link) {
  if (!link.sites.length) return el('span', 'hint', '沒有來源位置');
  const rest = link.siteCount - link.sites.length;
  return el('details', 'sites', el('summary', '', link.siteCount + ' 處來源'),
    el('ul', 'mono', ...link.sites.map(site => el('li', '', place(site))),
      rest > 0 ? el('li', 'hint', '另有 ' + rest + ' 處未列出') : null));
}

export function facts(entries) {
  return el('dl', '', ...entries.flatMap(([term, value]) => [el('dt', '', term), el('dd', '', value)]));
}

export function listText({ title, scope, summary, links, caveat }) {
  const name = item => (item.operations || item.internal ? item.name : item.service + ' ' + item.name + ' @ ' + item.version);
  return [title + '（' + scope + '）', summary,
    ...links.map(link => '- ' + name(link.caller) + ' → ' + name(link.callee) +
      '（' + bases[link.basis] + (link.sites?.length ? '，' + link.sites.map(place).join('、') : '') + '）'),
    caveat].join('\n');
}
