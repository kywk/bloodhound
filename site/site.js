import { createI18n } from './dogstack-i18n.js';

const LOCALE_KEY = 'bloodhound.site.locale';
const $ = id => document.getElementById(id);

// Pages keeps files for ten minutes, so ask whether a pack changed.
async function read(path) {
  const response = await fetch(new URL('./locales/' + path, import.meta.url), { cache: 'no-cache' });
  if (!response.ok) throw new Error(path + ': HTTP ' + response.status);
  return response.json();
}

const manifest = await read('manifest.json');
const i18n = createI18n({ manifest, load: async tag => ({ site: await read(tag + '/site.json') }) });
const t = (key, params) => i18n.t('site.' + key, params);

function savedLocale() {
  try {
    const saved = localStorage.getItem(LOCALE_KEY);
    if (manifest.locales.some(({ tag }) => tag === saved)) return saved;
  } catch {
    // Without storage the visitor gets the default language.
  }
  return manifest.default;
}

let toastTimer;
function showToast(message) {
  const el = $('toast');
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2800);
}

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(t('wb.toastCopied', { label }));
  } catch {
    showToast(t('wb.toastCopyFallback'));
  }
}

/* Keep both groups in the bar at every width. */
const headerBar = $('header-bar');
const navToggle = $('nav-toggle');
const narrow = matchMedia('(max-width: 1279px)');

function setMenu(open) {
  headerBar.classList.toggle('menu-open', open);
  navToggle.setAttribute('aria-expanded', String(open));
  if (open) $('site-nav').querySelector('a').focus();
}

narrow.addEventListener('change', () => setMenu(false));
navToggle.addEventListener('click', () => setMenu(!headerBar.classList.contains('menu-open')));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && headerBar.classList.contains('menu-open')) {
    setMenu(false);
    navToggle.focus();
  }
});
document.addEventListener('click', event => {
  if (!headerBar.classList.contains('menu-open') || navToggle.contains(event.target)) return;
  if (!headerBar.contains(event.target) || event.target.closest('a, [data-locale]')) {
    setMenu(false);
    if (!event.target.closest('a')) navToggle.focus({ preventScroll: true });
  }
});

/* Quick Start Copy */
$('copy-quickstart').addEventListener('click', () => {
  copyText($('qs-code').textContent.trim(), t('qs.copyLabel'));
});

/* Language */
const localeButtons = manifest.locales.map(({ tag, name }) => {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'locale-btn';
  button.dataset.locale = button.lang = tag;
  button.textContent = name;
  button.addEventListener('click', () => {
    if (tag !== i18n.locale) chooseLocale(tag);
  });
  return button;
});
document.querySelector('.locale-switch').replaceChildren(...localeButtons);

async function chooseLocale(tag) {
  try {
    await i18n.set(tag);
  } catch {
    showToast(t('nav.langFailed'));
    return;
  }
  try {
    localStorage.setItem(LOCALE_KEY, tag);
  } catch {
    // The choice still applies to this visit.
  }
}

function applyLocale() {
  document.documentElement.lang = i18n.locale;
  document.title = t('meta.title');
  document.querySelector('meta[name="description"]').content = t('meta.desc');

  for (const button of localeButtons) {
    const active = button.dataset.locale === i18n.locale;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  }
  for (const el of document.querySelectorAll('[data-i18n]')) {
    el.textContent = t(el.dataset.i18n);
  }
  for (const el of document.querySelectorAll('[data-i18n-aria]')) {
    el.setAttribute('aria-label', t(el.dataset.i18nAria));
  }
  for (const el of document.querySelectorAll('[data-i18n-href]')) {
    el.setAttribute('href', t(el.dataset.i18nHref));
  }
  for (const el of document.querySelectorAll('[data-i18n-alt]')) {
    el.setAttribute('alt', t(el.dataset.i18nAlt));
  }

  updateLabels();
  for (const frame of document.querySelectorAll('iframe[data-src]')) translateFrame(frame);
}

// The embedded product follows the homepage without reloading, so its state stays.
function translateFrame(frame) {
  frame.contentWindow?.dogstackLocale?.set(i18n.locale);
}

// Editing and reporting share one product session, including unsaved changes.
const tabs = [...document.querySelectorAll('[role="tab"]')];
const analysis = $('analysis').querySelector('iframe');
let active = tabs[0];

function updateLabels() {
  const key = active.dataset.i18n;
  $('instruction').textContent = t(key + '.tip');
  $(active.getAttribute('aria-controls')).querySelector('iframe').title = t(key);
  const strip = active.parentElement;
  strip.scrollLeft += active.getBoundingClientRect().left - strip.getBoundingClientRect().left
    - (strip.clientWidth - active.offsetWidth) / 2;
}

function selectTab(tab) {
  active = tab;
  for (const item of tabs) {
    item.setAttribute('aria-selected', String(item === tab));
    item.tabIndex = item === tab ? 0 : -1;
  }
  const panel = $(tab.getAttribute('aria-controls'));
  for (const item of [$('analysis'), $('graph')]) item.hidden = item !== panel;
  panel.setAttribute('aria-labelledby', tab.id);
  const frame = panel.querySelector('iframe');
  frame.dataset.view = tab.dataset.i18n;
  if (!frame.hasAttribute('src')) {
    // The switch can move while the frame is still loading.
    frame.addEventListener('load', () => translateFrame(frame));
    const url = new URL(frame.dataset.src, location.href);
    url.searchParams.set('lang', i18n.locale);
    frame.src = url;
  }
  else frame.dispatchEvent(new Event('previewchange'));
  updateLabels();
}

for (const [index, tab] of tabs.entries()) {
  tab.onclick = () => selectTab(tab);
  tab.onkeydown = event => {
    const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = tabs[(next + tabs.length) % tabs.length];
    selectTab(target);
    target.focus({ preventScroll: true });
  };
}

analysis.addEventListener('viewrequest', () => {
  if (!analysis.parentElement.hidden) selectTab($(analysis.dataset.view + '-tab'));
});
function followAnchor() {
  if (location.hash === '#explorer') {
    selectTab($('graph-tab'));
    $('workbench').scrollIntoView();
  } else if (location.hash === '#workbench') {
    selectTab($('edit-tab'));
  }
}
window.addEventListener('hashchange', followAnchor);
i18n.subscribe(applyLocale);
await i18n.set(savedLocale()).catch(() => i18n.set(manifest.default));
delete document.documentElement.dataset.text;
if (location.hash === '#explorer') followAnchor();
else selectTab(tabs[0]);
