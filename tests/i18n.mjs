import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import common from '../web/text-common.js';
import caseText from '../web/text-case.js';
import exploreText from '../web/text-explore.js';
import { addText, date, t } from '../web/i18n.js';

const web = new URL('../web/', import.meta.url);
const read = name => readFileSync(new URL(name, web), 'utf8');
const han = /\p{Script=Han}/u;
const pages = { 'index.html': caseText, 'explore.html': exploreText };
const names = text => [...new Set([...text.matchAll(/\{(\w+)/g)].map(match => match[1]))].sort();

// Both languages hold the same keys and take the same values.
for (const table of [common, caseText, exploreText]) {
  assert.deepEqual(Object.keys(table).sort(), ['en', 'zh-TW']);
  assert.deepEqual(Object.keys(table.en), Object.keys(table['zh-TW']));
  for (const [key, text] of Object.entries(table.en)) {
    assert.ok(text.trim() && table['zh-TW'][key].trim(), key);
    assert.ok(!han.test(text), key);
    assert.deepEqual(names(text), names(table['zh-TW'][key]), key);
  }
}
for (const table of Object.values(pages)) {
  assert.deepEqual(Object.keys(table.en).filter(key => key in common.en), [], 'a page must not replace a shared text');
}

// Static markup keeps the Chinese text in place. It must match the table, and none may be left unmarked.
const keys = { ...common['zh-TW'], ...caseText['zh-TW'], ...exploreText['zh-TW'] };
for (const [name, table] of Object.entries(pages)) {
  const known = { ...common['zh-TW'], ...table['zh-TW'] };
  let html = read(name);
  for (const [, tag] of html.matchAll(/<([a-z][^>]*)>/g)) {
    for (const [attribute, mark] of [['aria-label', 'label'], ['title', 'title'], ['placeholder', 'placeholder']]) {
      const text = tag.match(new RegExp(`(?<![\\w-])${attribute}="([^"]*)"`))?.[1];
      const key = tag.match(new RegExp(`data-i18n-${mark}="([^"]*)"`))?.[1];
      if (key || han.test(text)) assert.equal(text, known[key], `${name} ${tag}`);
    }
  }
  html = html.replace(/<svg (?![^>]*class="graph")[^]*?<\/svg>/g, '');
  html = html.replace(/<[^>]*data-i18n="([^"]+)"[^>]*>([^<]*)/g, (_, key, text) => {
    assert.equal(text.trim(), known[key], `${name} ${key}`);
    return '';
  }).replace(/<[^>]*>/g, '');
  assert.ok(!han.test(html), `${name} has unmarked text: ${html.match(/.*\p{Script=Han}.*/u)?.[0]}`);
}

// Text in the modules goes through the tables. The rest is server text to compare and synthetic data.
const kept = ["hop.use === '上游變更'", "before: '未稅金額', after: '含稅金額'", "'繁體中文'"];
let used = read('index.html') + read('explore.html');
for (const name of readdirSync(web).filter(file => file.endsWith('.js') && !/^(text-|theme|i18n)/.test(file))) {
  const source = read(name);
  used += source;
  const rest = kept.reduce((text, part) => text.replace(part, ''), source);
  assert.ok(!han.test(rest), `${name}: ${rest.match(/.*\p{Script=Han}.*/u)?.[0]}`);
  for (const [, key] of source.matchAll(/\bt\('([\w.]+)'[,)]/g)) assert.ok(key in keys, `${name} ${key}`);
}
const parts = new Set([...used.matchAll(/['"`]([a-zA-Z]+\.[\w.]*)['"`$]/g)].map(match => match[1]));
const prefixes = [...parts].filter(part => part.endsWith('.'));
for (const group of ['direction', 'kind', 'mode', 'verdict']) prefixes.push(group + '.');
assert.deepEqual(Object.keys(keys).filter(key => !parts.has(key) && !prefixes.some(prefix => key.startsWith(prefix))), []);

// Whole sentences with values, singular and plural words, numbers and dates.
addText(caseText);
assert.equal(t('path.count', { n: 1200 }), '1200 條');
globalThis.dogstackLocale = { value: 'en' };
assert.equal(t('path.count', { n: 1 }), '1 path');
assert.equal(t('path.count', { n: 1200 }), '1,200 paths');
assert.equal(t('stats.show.unknown', { n: 2 }), 'View 2 paths that need review');
assert.equal(t('case.operation'), 'Upstream operation');
assert.equal(t('example.applied', { name: 'GET /orders/{id}' }), 'Applied “GET /orders/{id}”');
assert.match(date('2026-01-02T00:03:04'), /^Jan 2, 2026, 00:03:04$/);
