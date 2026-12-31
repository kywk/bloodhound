import { createI18n } from './dogstack-i18n.js';

// Joins the shared language runtime to plain DOM nodes. The page lists its
// packs in <html data-packs>. Every module that imports this one waits for them.
const page = globalThis.document;
const folder = new URL('./locales/', import.meta.url);
let i18n, report, failed;

async function download(path) {
  const response = await fetch(new URL(path, folder));
  if (!response.ok) throw new Error(path + ': HTTP ' + response.status);
  return response.json();
}

// Tests pass their own reader. The first language loads next to the manifest.
export async function start(names, read = download) {
  const packs = tag => Promise.all(names.map(name => read(`${tag}/${name}.json`)));
  const wanted = globalThis.window?.dogstackLocale?.value;
  let early = wanted && packs(wanted);
  early?.catch(() => {}); // load() below reports it
  const manifest = await read('manifest.json');
  i18n = createI18n({
    manifest,
    async load(tag) {
      const own = (tag === wanted && early) || packs(tag);
      early = null;
      // The server already writes the source language.
      const [texts, server] = await Promise.all([own, tag === manifest.source ? {} : read(tag + '/server.json')]);
      return { ...Object.fromEntries(names.map((name, i) => [name, texts[i]])), server };
    }
  });
  i18n.onError = () => {
    failed = globalThis.window.dogstackLocale.value;
    if (page) page.documentElement.lang = i18n.locale;
    report?.(failed);
  };
  await i18n.start();
}

export const t = (key, params) => i18n.t(key, params);
export const locales = () => i18n.locales;
export const locale = () => i18n.locale;
export const onLanguage = notify => i18n.subscribe(notify);
export const chooseLanguage = tag => i18n.set(tag).catch(() => report?.(tag));

// The handler gets the language that could not be loaded. The page stays in the one it has.
export function onLanguageError(handler) {
  report = handler;
  if (failed) handler(failed);
}

// A sentence from the server with its code, as { code, params }.
export const server = (note, text) => i18n.server(note?.code, note?.params, text);

export const date = value => i18n.date(value, {
  year: 'numeric', month: t('common.dateMonth'), day: 'numeric',
  hour: 'numeric', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
});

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

function update() {
  const walker = page.createTreeWalker(page.documentElement, 5);
  while (walker.nextNode()) {
    for (const write of writers.get(walker.currentNode)?.values() || []) write();
  }
}

if (page) {
  try {
    await start(page.documentElement.dataset.packs.split(' '));
  } catch (error) {
    // Without any pack there are no words to show, so offer a reload only.
    const retry = page.createElement('button');
    retry.className = 'reload';
    retry.textContent = '↻';
    retry.ariaLabel = 'Reload';
    retry.onclick = () => location.reload();
    page.body.replaceChildren(retry);
    page.documentElement.dataset.text = 'failed';
    throw error;
  }
  const refresh = () => {
    page.documentElement.lang = locale();
    update();
  };
  onLanguage(refresh);
  translate(page);
  refresh();
  page.documentElement.dataset.text = 'ready';
}
