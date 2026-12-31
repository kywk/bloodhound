import common from './text-common.js';

// Interface text in two languages. The choice itself lives in theme.js.
// Each page adds its own table. Both languages must hold the same keys.
const tables = { 'zh-TW': {}, en: {} };
const page = globalThis.document;
const locale = () => (globalThis.dogstackLocale?.value === 'en' ? 'en' : 'zh-TW');

const number = value => value.toLocaleString(locale(), { useGrouping: locale() === 'en' });

// {n} takes a value, {n|path|paths} picks the singular or plural word.
export function t(key, values = {}) {
  const text = tables[locale()][key] ?? key;
  return text.replace(/\{(\w+)(?:\|([^|}]*)\|([^}]*))?\}/g, (_, name, one, many) => {
    const value = values[name];
    if (many !== undefined) return value === 1 ? one : many;
    return typeof value === 'number' ? number(value) : value;
  });
}

export function date(value) {
  const when = new Date(value);
  return locale() === 'en'
    ? when.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'medium', hourCycle: 'h23' })
    : when.toLocaleString('zh-TW', { hour12: false });
}

// Labels may be plain data or a function that reads the current language.
export const say = label => (typeof label === 'function' ? label() : label);

// Nodes remember how to write themselves, so a language change touches only
// text. Input, filters, paging, open details and focus stay as they are.
const writers = new WeakMap();

export function bind(node, name, write) {
  if (!writers.has(node)) writers.set(node, new Map());
  writers.get(node).set(name, write);
  write();
}

export function live(label) {
  const node = page.createTextNode('');
  bind(node, 'text', () => { node.data = say(label) ?? ''; });
  return node;
}

export const setText = (node, label) => node.replaceChildren(typeof label === 'function' ? live(label) : label);
export const setAttr = (node, name, label) => bind(node, name, () => node.setAttribute(name, say(label)));

// Static markup names its keys: data-i18n for the element's own text, the rest for attributes.
const attributes = { i18nLabel: 'aria-label', i18nTitle: 'title', i18nPlaceholder: 'placeholder' };
const marked = '[data-i18n], [data-i18n-label], [data-i18n-title], [data-i18n-placeholder]';

export function translate(root) {
  for (const node of root.querySelectorAll(marked)) {
    const key = node.dataset.i18n;
    if (key) {
      const text = [...node.childNodes].find(child => child.nodeType === 3 && child.data.trim());
      const [, before, after] = text.data.match(/^(\s*)[^]*?(\s*)$/);
      bind(text, 'text', () => { text.data = before + t(key) + after; });
    }
    for (const [name, attribute] of Object.entries(attributes)) {
      const id = node.dataset[name];
      if (id) setAttr(node, attribute, () => t(id));
    }
  }
}

export function addText(table) {
  for (const [name, entries] of Object.entries(table)) Object.assign(tables[name], entries);
}

// Called by each page module once its table is in place.
export function startText(table) {
  addText(table);
  if (!page) return;
  translate(page);
  page.documentElement.dataset.text = 'ready';
}

function update() {
  const walker = page.createTreeWalker(page.documentElement, 5);
  while (walker.nextNode()) {
    for (const write of writers.get(walker.currentNode)?.values() || []) write();
  }
}

addText(common);
if (page) globalThis.addEventListener('dogstack:locale', update);
