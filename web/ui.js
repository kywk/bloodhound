const $ = id => document.getElementById(id);
const directions = { input: '輸入', output: '輸出', changing: '雙向', tables: '表格' };
const kinds = {
  semantic_change: '語意變更', add: '新增欄位', remove: '移除欄位',
  type_change: '型別變更', add_enum_value: '新增列舉值', retire: '操作下架'
};
const modes = { off: '停用', llm: '直連 LLM', a2a: '外部 Agent · A2A', corgi: 'Corgi Agent' };
let toastTimer;

function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children.filter(item => item != null));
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
  select.replaceChildren(...Object.entries(entries).map(([key, label]) => new Option(label, key)));
  if (Object.hasOwn(entries, value)) select.value = value;
}

function error(id, message, retry) {
  const box = $(id);
  box.hidden = !message;
  box.replaceChildren(message || '');
  if (retry) box.append(button('link', '重試', retry));
}

function toast(message) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 3200);
}

function date(value) {
  return value ? new Date(value).toLocaleString('zh-TW', { hour12: false }) : '目前部署';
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
    const failure = new Error(data?.error || '無法取得有效回應（HTTP ' + response.status + '）');
    failure.status = response.status;
    throw failure;
  }
  return { data, etag: response.headers.get('ETag') };
}

function renderGaps(container, gaps) {
  container.replaceChildren();
  if (!gaps?.length) return;
  const details = el('details', 'gaps',
    el('summary', '', icon('warn'), '資料缺口 · ' + gaps.length),
    el('ul', '', ...gaps.map(g => el('li', '', g))));
  container.append(details);
}

function modeOptions(select, enabled, value) {
  const entries = { off: modes.off };
  for (const key of enabled || []) {
    if (Object.hasOwn(modes, key)) entries[key] = modes[key];
  }
  options(select, entries, value);
}

export { $, directions, kinds, modes, el, icon, button, options, error, toast, date, api, renderGaps, modeOptions };

// Reset only the search inputs. Keep the selected operation, scope and sort.
export function clearFilters(inputs, refresh) {
  return button('outline', '清除篩選', () => {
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
  const prev = button('outline', '上一頁', () => show(page - 1));
  const next = button('outline', '下一頁', () => show(page + 1));
  const range = el('span', 'hint');
  range.setAttribute('role', 'status');
  nav.hidden = pages <= 1;
  nav.replaceChildren(prev, range, next);

  function show(index) {
    page = index;
    const start = page * size;
    const visible = items.slice(start, start + size);
    range.textContent = (start + 1) + '–' + (start + visible.length) + ' / ' + items.length;
    const focused = document.activeElement;
    prev.disabled = page === 0;
    next.disabled = page >= pages - 1;
    if (nav.contains(focused) && focused.disabled) {
      (prev.disabled ? next : prev).focus();
    }
    list.replaceChildren(...(visible.length ? visible.map(render) : [empty || '']));
    list.scrollTop = 0;
    onPage?.();
  }
  show(0);
}
