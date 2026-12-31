import { chooseLanguage, locale, locales, onLanguage, onLanguageError, t, translate } from './i18n.js';
import { toast } from './ui.js';

const header = document.querySelector('.top');
const exploring = header.dataset.page === 'explore';
const icon = path => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>`;
const text = key => `data-i18n="${key}">…`;
const row = (id, label, control) => `<div class="ds-pref"><span id="${id}" ${text(label)}</span>${control}</div>`;
const buttons = (id, options) => `<div class="ds-switch" role="group" aria-labelledby="${id}">${options.join('')}</div>`;
const themeRow = prefix => row(prefix + '-theme', 'shell.pref.theme', buttons(prefix + '-theme', ['system', 'light', 'dark'].map(value =>
  `<button type="button" class="ds-option" data-theme-choice="${value}" ${text('shell.pref.theme.' + value)}</button>`)));
// Each language keeps its own name in every interface. A long list becomes a select.
const languageRow = prefix => row(prefix + '-language', 'shell.pref.language', locales().length > 3
  ? `<select class="locale-select" aria-labelledby="${prefix}-language">${locales().map(({ tag, name }) =>
    `<option value="${tag}" lang="${tag}">${name}</option>`).join('')}</select>`
  : buttons(prefix + '-language', locales().map(({ tag, name }) =>
    `<button type="button" class="ds-option" data-locale-choice="${tag}" lang="${tag}">${name}</button>`)));
// Rows of the shared preferences menu, for the account menu and the sign-in page.
const preferences = prefix => themeRow(prefix) + languageRow(prefix);
const pageName = exploring ? 'shell.nav.explore' : 'shell.nav.impact';

header.innerHTML = `
  <div class="bar">
    <button id="nav-toggle" aria-label="" data-i18n-label="shell.nav.main" aria-expanded="false" aria-controls="pages">
      ${icon('M3 5h18M3 12h18M3 19h18')}
    </button>
    <a class="brand" href="/"><img src="/brand/mark.svg" width="38" height="38" alt="">Bloodhound</a>
    <nav id="pages" aria-label="" data-i18n-label="shell.nav.main">
      <a href="/" ${exploring ? '' : 'aria-current="page"'} data-i18n="shell.nav.impact">${icon('M4 3v17h17M9 15v-4m5 4V5m5 10V8')}…</a>
      <a id="explore" href="/explore.html" ${exploring ? 'aria-current="page"' : ''} data-i18n="shell.nav.explore">
        ${icon('M9 3h6v6H9zM3 15h6v6H3zm12 0h6v6h-6zM12 9v3m-6 3v-3h12v3')}…
      </a>
    </nav>
    <button id="more" aria-expanded="false" aria-controls="account" aria-label="" title="" data-i18n-label="shell.nav.more" data-i18n-title="shell.nav.more">
      <span id="avatar" aria-hidden="true">…</span><span id="user"></span>${icon('m6 9 6 6 6-6')}
    </button>
    <div id="account" hidden>
      <small ${text('shell.account.workspace')}</small><strong id="project"></strong>
      <small ${text('shell.account.user')}</small><strong id="identity"></strong>
      ${exploring ? '' : '<button id="admin" hidden data-i18n="shell.account.ai"><svg class="icon" aria-hidden="true"><use href="#i-sliders"/></svg>…</button>'}
      <div class="account-prefs">${exploring ? languageRow('account') : preferences('account')}</div>
    </div>
  </div>
  <div class="context">
    <span id="workspace-name" ${text('shell.nav.tools')}</span>${icon('m9 6 6 6-6 6')}
    <span ${text(pageName)}</span>
    <span id="demo" class="ds-status" data-tone="accent" hidden ${text('shell.nav.demo')}</span>
  </div>
  <div class="ds-head"><h1 class="ds-title" ${text(exploring ? 'shell.nav.explore' : 'shell.page.impact')}</h1></div>`;
translate(header);

function markChoices() {
  for (const option of document.querySelectorAll('[data-theme-choice]')) {
    option.setAttribute('aria-pressed', option.dataset.themeChoice === window.dogstackTheme.choice);
  }
  for (const option of document.querySelectorAll('[data-locale-choice]')) {
    option.setAttribute('aria-pressed', option.dataset.localeChoice === locale());
  }
  for (const select of document.querySelectorAll('.locale-select')) select.value = locale();
}
markChoices();
addEventListener('dogstack:theme', markChoices);
onLanguage(() => {
  markChoices();
  const failed = document.querySelector('#toast:has(button)');
  if (failed) failed.hidden = true;
});
document.addEventListener('click', event => {
  const option = event.target.closest('[data-theme-choice], [data-locale-choice]');
  if (option?.dataset.themeChoice) window.dogstackTheme.set(option.dataset.themeChoice);
  else if (option) chooseLanguage(option.dataset.localeChoice);
});
document.addEventListener('change', event => {
  if (event.target.matches('.locale-select')) chooseLanguage(event.target.value);
});
onLanguageError(tag => {
  markChoices();
  toast(() => t('shell.pref.languageFailed'), () => chooseLanguage(tag));
});

const byId = id => document.getElementById(id);
const narrow = matchMedia('(max-width: 960px)');
let open;
function close(restore = true) {
  if (!open) return;
  open.setAttribute('aria-expanded', 'false');
  if (restore) open.focus();
  open = null;
  byId('account').hidden = true;
  byId('pages').hidden = narrow.matches;
}

function layout() {
  const inNav = byId('pages').contains(document.activeElement);
  close(byId('account').contains(document.activeElement));
  byId('pages').hidden = narrow.matches;
  if (inNav && narrow.matches) byId('nav-toggle').focus();
}
layout();
narrow.addEventListener('change', layout);
for (const toggle of [byId('nav-toggle'), byId('more')]) {
  toggle.onclick = () => {
    if (toggle === open) return close();
    close(false);
    open = toggle;
    toggle.setAttribute('aria-expanded', 'true');
    byId(toggle.getAttribute('aria-controls')).hidden = false;
    if (toggle === byId('nav-toggle')) byId('pages').querySelector('a').focus();
  };
}
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') close();
});
function outside(target) {
  return open && !open.contains(target) && !byId(open.getAttribute('aria-controls')).contains(target);
}
document.addEventListener('focusin', event => {
  if (outside(event.target)) close(false);
});
document.addEventListener('click', event => {
  if (outside(event.target)) close();
});
byId('admin')?.addEventListener('click', () => close());

export function showIdentity({ project, user, demo }) {
  byId('project').textContent = byId('workspace-name').textContent = project;
  byId('identity').textContent = byId('user').textContent = user;
  byId('avatar').textContent = Array.from(user || '?')[0].toUpperCase();
  byId('demo').hidden = !demo;
}

// Only the site proxy can authenticate. Preserve the full deep link on retry.
export function showSignIn() {
  close(false);
  const entry = document.createElement('section');
  entry.className = 'entry';
  entry.innerHTML = `
    <button type="button" class="ds-prefs-button" popovertarget="entry-prefs" data-i18n="shell.pref.open">${icon('M3 6h3m6 0h9M3 18h9m6 0h3M12 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0m6 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0')}…</button>
    <div class="ds-prefs" id="entry-prefs" popover>${preferences('entry')}</div>
    <div class="poster ds-art">
      <img src="/brand/hero.webp" width="1280" height="640" alt="">
      <strong>Bloodhound</strong><span ${text('shell.entry.tagline')}</span>
    </div>
    <div class="access">
      <h1 ${text('shell.entry.title')}</h1>
      <div>${icon('M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6')}
        <strong ${text('shell.entry.proxy')}</strong>
        <p ${text('shell.entry.steps')}</p>
      </div>
      <button ${text('shell.entry.retry')}</button>
      <p ${text('shell.entry.help')}</p>
    </div>`;
  header.hidden = document.querySelector('main').hidden = true;
  translate(entry);
  document.body.prepend(entry);
  markChoices();
  const retry = entry.querySelector('.access button');
  retry.onclick = () => location.reload();
  retry.focus();
}
