import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { date, start, t } from '../web/i18n.js';

const root = new URL('../', import.meta.url);
const read = name => readFileSync(new URL(name, root), 'utf8');
const json = name => JSON.parse(read(name));
const pack = async name => json('web/locales/' + name);
const path = name => fileURLToPath(new URL(name, root));
const han = /\p{Script=Han}/u;

// The Go server and the adapters each own a part of the list. Their tests compare it with the code.
const lists = json('tests/server-messages.json');
const sentences = { ...lists.adapters, ...lists.server };
for (const [code, text] of Object.entries(lists.adapters)) assert.equal(sentences[code], text, code);

// Files, keys, placeholders, plurals, pages and server codes.
const scratch = mkdtempSync(join(tmpdir(), 'bh-codes-'));
try {
  const codes = join(scratch, 'codes.json');
  writeFileSync(codes, JSON.stringify(Object.keys(sentences)));
  const check = (...args) => execFileSync(process.execPath, [path('ci/dogstack-i18n-check.mjs'), ...args], { stdio: 'inherit' });
  check(path('web/locales'), '--html', path('web/index.html'), '--html', path('web/explore.html'), '--codes', codes);
  check(path('site/locales'));
} finally {
  rmSync(scratch, { recursive: true });
}

const { source, locales } = json('web/locales/manifest.json');
const values = text => [...text.matchAll(/\{(\w+)/g)].map(match => match[1]).sort();
for (const { tag } of locales) {
  if (tag === source) continue;
  for (const file of readdirSync(new URL(`web/locales/${tag}/`, root))) {
    const text = read(`web/locales/${tag}/${file}`);
    assert.ok(tag.startsWith('zh') || !han.test(text), `${tag}/${file} has Chinese: ${text.match(/.*\p{Script=Han}.*/u)?.[0]}`);
  }
  const server = json(`web/locales/${tag}/server.json`);
  for (const [code, text] of Object.entries(server)) assert.deepEqual(values(text), values(sentences[code]), code);
}

// The static demo repeats the server's sentences.
const demo = read('site/demo-api.js').match(/const MESSAGES = (\{[^]*?\n {2}\});/)[1];
const copied = Function('return ' + demo)();
for (const [code, text] of Object.entries(copied)) assert.equal(text, sentences[code], 'site/demo-api.js ' + code);

// Every key a page asks for is in one of its packs, and every key is used.
const texts = Object.fromEntries(readdirSync(new URL(`web/locales/${source}/`, root)).map(file => [file.slice(0, -5), json(`web/locales/${source}/${file}`)]));
const keys = new Set(Object.entries(texts).flatMap(([name, entries]) => Object.keys(entries).map(key => name + '.' + key)));
const modules = readdirSync(new URL('web/', root)).filter(file => file.endsWith('.js') && !/^(dogstack|theme|i18n)/.test(file));
let used = "'common.dateMonth'";
for (const name of ['index.html', 'explore.html']) {
  const html = read('web/' + name);
  used += html;
  const packs = html.match(/data-packs="([^"]+)"/)[1].split(' ');
  for (const [, key] of html.matchAll(/data-i18n(?:-\w+)?="([^"]*)"/g)) {
    assert.ok(keys.has(key) && packs.includes(key.split('.')[0]), `${name} ${key}`);
  }
  assert.ok(!han.test(html), `${name} has text outside the packs: ${html.match(/.*\p{Script=Han}.*/u)?.[0]}`);
}
for (const name of modules) {
  const script = read('web/' + name);
  used += script;
  // The synthetic case is data. It is sent as written in every language.
  const rest = script.replace("before: '未稅金額', after: '含稅金額'", '');
  assert.ok(!han.test(rest), `${name}: ${rest.match(/.*\p{Script=Han}.*/u)?.[0]}`);
  assert.ok(!/['"](?:zh(?:-\w+)*|en(?:-\w+)*)['"]/.test(script), name + ' names a language');
  for (const [, key] of script.matchAll(/\bt\('([\w.]+)'[,)]/g)) assert.ok(keys.has(key), `${name} ${key}`);
}
const parts = new Set([...used.matchAll(/['"`]([a-zA-Z]+\.[\w.]*)['"`$]/g)].map(match => match[1]));
const prefixes = [...parts].filter(part => part.endsWith('.'));
for (const group of ['direction', 'kind', 'mode', 'verdict']) prefixes.push(`common.${group}.`);
assert.deepEqual([...keys].filter(key => !parts.has(key) && !prefixes.some(prefix => key.startsWith(prefix))), []);

// The homepage markup is its default language, so visitors and crawlers read it at once.
const home = read('site/index.html');
const { default: first } = json('site/locales/manifest.json');
const site = json(`site/locales/${first}/site.json`);
const plain = text => text.replaceAll('&amp;', '&');
for (const [, key, text] of home.matchAll(/<[^>]*data-i18n="([^"]+)"[^>]*>([^<]*)/g)) assert.equal(plain(text), site[key], key);
for (const [tag] of home.matchAll(/<[^>]*data-i18n-(?:aria|alt)="[^>]*>/g)) {
  for (const [mark, attribute] of [['aria', 'aria-label'], ['alt', 'alt']]) {
    const key = tag.match(new RegExp(`data-i18n-${mark}="([^"]+)"`))?.[1];
    if (key) assert.equal(plain(tag.match(new RegExp(` ${attribute}="([^"]*)"`))[1]), site[key], key);
  }
}

// Whole sentences with values, plural forms, numbers and dates.
await start(['common', 'case', 'report'], pack);
assert.equal(t('report.path.count', { count: 1200 }), '1200 條');
assert.equal(date('2026-01-02T00:03:04').replace(/\s/, ' '), '2026/1/2 00:03:04');
globalThis.window = { dogstackLocale: { value: 'en' }, addEventListener() {} };
await start(['common', 'case', 'report'], pack);
assert.equal(t('report.path.count', { count: 1 }), '1 path');
assert.equal(t('report.path.count', { count: 1200 }), '1,200 paths');
assert.equal(t('report.stats.show.unknown', { count: 2 }), 'View 2 paths that need review');
assert.equal(t('case.operation'), 'Upstream operation');
assert.equal(t('case.example.applied', { name: 'GET /orders/{id}' }), 'Applied “GET /orders/{id}”');
assert.match(date('2026-01-02T00:03:04'), /^Jan 2, 2026, 00:03:04$/);
