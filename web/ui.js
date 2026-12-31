import { bind, date as format, live, say, server, setText, t } from './i18n.js';
import { modes } from './terms.js';

const $ = id => document.getElementById(id);
let toastTimer;

// Children can be functions. Those follow the interface language.
function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children.filter(item => item != null).map(item => (typeof item === 'function' ? live(item) : item)));
  return node;
}

function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '#i-' + name);
  svg.append(use);
  return svg;
}

function button(cls, label, action) {
  const b = el('button', cls, label);
  b.type = 'button';
  b.addEventListener('click', action);
  return b;
}

function options(select, entries, value) {
  select.replaceChildren(...Object.keys(entries).map(key => {
    const option = new Option('', key);
    bind(option, 'text', () => { option.text = say(entries[key]); });
    return option;
  }));
  if (Object.hasOwn(entries, value)) select.value = value;
}

function error(id, message, retry) {
  const box = $(id);
  box.hidden = !message;
  setText(box, message || '');
  if (retry) box.append(button('link', () => t('common.retry'), retry));
}

// Follows the language, from the server's code when it sent one.
export const reason = err => err.label || err.message;

// With a retry the message stays until it is used or replaced.
function toast(message, retry) {
  const box = $('toast');
  const hide = () => { box.hidden = true; };
  clearTimeout(toastTimer);
  box.replaceChildren(el('span', '', message));
  if (retry) box.append(' ', button('link', () => t('common.retry'), () => { hide(); retry(); }));
  else toastTimer = setTimeout(hide, 3200);
  box.hidden = false;
}

const stateTones = {
  idle: '', running: 'info', loading: 'info', done: 'success', saved: 'success', stale: 'warning', failed: 'danger'
};
export const getState = () => $('state').dataset.state;
export function setState(state) {
  setText($('state'), () => t('report.state.' + state));
  $('state').dataset.state = state;
  $('state').dataset.tone = stateTones[state];
}

// Tabs in place. Every panel stays in the DOM, so filters and input survive.
export function initTabs(list) {
  const tabs = [...list.querySelectorAll('[role="tab"]')];
  function select(tab, focus = false) {
    for (const item of tabs) {
      const active = item === tab;
      item.setAttribute('aria-selected', active);
      item.tabIndex = active ? 0 : -1;
      $(item.getAttribute('aria-controls')).hidden = !active;
    }
    if (focus) tab.focus();
  }
  for (const tab of tabs) tab.onclick = () => select(tab);
  list.addEventListener('keydown', event => {
    const shown = tabs.filter(tab => !tab.hidden);
    const index = shown.indexOf(document.activeElement);
    const next = {
      ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: shown.length - 1
    }[event.key];
    if (next === undefined || index < 0 || event.ctrlKey || event.metaKey || event.altKey) return;
    event.preventDefault();
    select(shown[(next + shown.length) % shown.length], true);
  });
  return select;
}

function date(value) {
  return value ? format(value) : t('common.now');
}

async function api(path, body, method) {
  const { data } = await request(path, { body, method });
  return data;
}

export async function request(path, { body, method = body ? 'POST' : 'GET', signal, etag } = {}) {
  const headers = {};
  if (body) headers['Content-Type'] = 'application/json';
  if (etag) headers['If-None-Match'] = etag;
  const response = await fetch('/api/' + path, {
    method, signal, headers, cache: 'no-store', mode: 'same-origin',
    body: body ? JSON.stringify(body) : undefined
  });
  if (response.status === 304 && etag) return { etag };
  const data = response.status === 204 ? {} : await response.json().catch(() => null);
  if (!response.ok || !data || data.error) {
    const label = () => (data?.error ? server(data, data.error) : t('common.http', { status: response.status }));
    const failure = new Error(label());
    failure.label = label;
    failure.status = response.status;
    throw failure;
  }
  return { data, etag: response.headers.get('ETag') };
}

// Any answer with gaps lists their codes in the same order.
export const gapTexts = ({ gaps, gapCodes }) => (gaps || []).map((gap, i) => () => server(gapCodes?.[i], say(gap)));

function renderGaps(container, data) {
  const gaps = gapTexts(data);
  container.replaceChildren();
  if (!gaps.length) return;
  const details = el('details', 'gaps',
    el('summary', '', icon('warn'), () => t('common.gaps', { count: gaps.length })),
    el('ul', '', ...gaps.map(g => el('li', '', g))));
  container.append(details);
}

function modeOptions(select, enabled, value) {
  const entries = { off: () => modes.off };
  for (const key of enabled || []) {
    if (Object.hasOwn(modes, key)) entries[key] = () => modes[key];
  }
  options(select, entries, value);
}

export { $, el, icon, button, options, error, toast, date, api, renderGaps, modeOptions };

// Reset only the search inputs. Keep the selected operation, scope and sort.
export function clearFilters(inputs, refresh) {
  return button('outline', () => t('common.clearFilters'), () => {
    for (const input of inputs) input.value = '';
    refresh();
    inputs[0].focus();
  });
}

// Keep only the current page in the DOM. Native controls preserve focus when
// paging, and each new search starts from the first matching item.
export function pagedList(list, nav, items, render, { size = 20, empty, onPage } = {}) {
  let page = 0;
  const pages = Math.ceil(items.length / size);
  const prev = button('outline', () => t('common.previous'), () => show(page - 1));
  const next = button('outline', () => t('common.next'), () => show(page + 1));
  const range = el('span', 'hint');
  range.setAttribute('role', 'status');
  nav.hidden = pages <= 1;
  nav.replaceChildren(prev, range, next);

  function show(index) {
    page = index;
    const start = page * size;
    const visible = items.slice(start, start + size);
    const values = { from: start + 1, to: start + visible.length, total: items.length };
    setText(range, () => t('common.range', values));
    const focused = document.activeElement;
    prev.disabled = page === 0;
    next.disabled = page >= pages - 1;
    if (nav.contains(focused) && focused.disabled) {
      (prev.disabled ? next : prev).focus();
    }
    list.replaceChildren(...(visible.length ? visible.map(render) : [typeof empty === 'function' ? live(empty) : empty || '']));
    list.scrollTop = 0;
    onPage?.();
  }
  show(0);
}

// The clipboard needs permission and a secure page. Offer the text otherwise.
export async function copyText(text, done) {
  try {
    await navigator.clipboard.writeText(text);
    toast(done);
  } catch {
    window.prompt(t('common.clipboard'), text);
  }
}

// Ctrl or Cmd plus one key. A dialog keeps the keyboard to itself.
export function onShortcut(key, hint, action) {
  const mac = /Mac|iPhone|iPad/.test(navigator.platform);
  if (hint) hint.textContent = (mac ? '⌘ ' : 'Ctrl ') + key.toUpperCase();
  document.addEventListener('keydown', event => {
    if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey || event.isComposing ||
      event.key.toLowerCase() !== key.toLowerCase()) return;
    event.preventDefault();
    if (!document.querySelector('dialog[open]')) action();
  });
}

// Enter takes the first match. Arrows move between the search box and the list.
export function arrowKeys(input, list) {
  const items = () => [...list.querySelectorAll('.result')];
  input.addEventListener('keydown', event => {
    if (event.isComposing || !['Enter', 'ArrowDown'].includes(event.key)) return;
    event.preventDefault();
    if (event.key === 'Enter') items()[0]?.click();
    else items()[0]?.focus();
  });
  list.addEventListener('keydown', event => {
    if (!['ArrowDown', 'ArrowUp'].includes(event.key)) return;
    const all = items();
    const index = all.indexOf(document.activeElement);
    if (index < 0) return;
    event.preventDefault();
    (all[index + (event.key === 'ArrowDown' ? 1 : -1)] || (index ? all[index] : input)).focus();
  });
}
