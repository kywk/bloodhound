const LOCALE_KEY = 'bloodhound.site.locale';
const $ = id => document.getElementById(id);

const I18N = {
  en: {
    'meta.title': 'Bloodhound · API Change Impact Analysis & Architecture Explorer',
    'meta.desc': 'Bloodhound traces HTTP API and SAP RFC field changes hop-by-hop across real service versions, separating Affected, Needs Review, and Excluded downstream paths with source-code evidence.',
    'a11y.skip': 'Skip to main content',
    'nav.toggle': 'Toggle navigation menu',
    'nav.brandAria': 'Bloodhound Home',
    'nav.primary': 'Primary navigation',
    'nav.coreValue': 'Example',
    'nav.preview': 'UI Preview',
    'nav.verdicts': 'How It Works',
    'nav.quickstart': 'Quick Start',
    'nav.langGroup': 'Language switcher',
    'nav.demo': 'Live Demo',
    'hero.title': 'See which services and screens an API change affects',
    'hero.lead': 'Bloodhound traces HTTP API and SAP RFC fields through deployed code and shows where each field is used.',
    'hero.ctaDemo': 'Open Live Demo',
    'hero.ctaPreview': 'Try the Preview',
    'hero.artAlt': 'Bloodhound tracing field changes across interconnected services and UI screens',
    'hero.diagramTitle': 'Hop-by-Hop Trace',
    'hero.diagramAria': 'Flow diagram from upstream operation through downstream service and API to frontend screen',
    'diag.origin': 'Upstream Op',
    'diag.service': 'Downstream',
    'diag.api': 'API',
    'diag.screen': 'UI Screen',
    'cv.heading': 'What if order amounts now include tax?',
    'edit': 'Change Case',
    'report': 'Impact Report',
    'graph': 'Architecture Explorer',
    'synthetic': 'Interactive demo · Synthetic data · Chinese UI',
    'edit.tip': 'Choose a sample or edit a field, then select 開始分析 to run the analysis.',
    'report.tip': 'Filter paths by verdict and open 證據 to inspect the source.',
    'graph.tip': 'Select an API to trace its callers and callees.',
    'wb.openDemo': 'Full Demo',
    'wb.toastCopied': 'Copied {label}',
    'wb.toastCopyFallback': 'Clipboard unavailable; please select and copy manually',
    'cap.heading': 'How Bloodhound checks each path',
    'cap.legendAria': 'Three Verdict Types',
    'cap.vAffectedTitle': 'Affected',
    'cap.vAffectedDesc': 'Billing still adds tax, so checkout could charge it twice.',
    'cap.vUnknownTitle': 'Needs Review',
    'cap.vUnknownDesc': 'The audit service picks fields at runtime. Check whether it reads the amount.',
    'cap.vExcludedTitle': 'Excluded',
    'cap.vExcludedDesc': 'The status API ignores the amount and returns only the order status.',
    'cap.c1Title': 'Field usage',
    'cap.c1Desc': 'Trace renames, calculations and forwarding. Exclude a path only when the code rules out impact. Incomplete evidence needs review.',
    'cap.c2Title': 'Versions',
    'cap.c2Desc': 'Choose a deployment time or pin service commits. The report flags missing versions.',
    'cap.c3Title': 'Optional AI review',
    'cap.c3Desc': 'AI can suggest checks after the report is saved. It cannot change verdicts.',
    'cap.c4Title': 'Read access',
    'cap.c4Desc': 'Production sites recheck access each time you open a report or view source evidence.',
    'qs.heading': 'Quick Start',
    'qs.desc': 'Run the synthetic demo locally with Go 1.26 or later.',
    'qs.shell': 'Shell',
    'qs.copyBtn': 'Copy Command',
    'qs.copyLabel': 'quick-start command',
    'qs.docsTitle': 'Documentation',
    'qs.d1Title': 'User Guide',
    'qs.d2Title': 'Deployment Guide',
    'qs.d3Title': 'CI Indexing Examples',
    'qs.d4Title': 'Design Specification',
    'footer.navAria': 'Footer navigation',
    'footer.demo': 'Live Demo',
    'footer.repo': 'GitHub Repository',
    'footer.spec': 'Product Spec',
    'footer.license': 'License',
  },

  'zh-TW': {
    'meta.title': 'Bloodhound · API 欄位變更影響分析與架構探索',
    'meta.desc': 'Bloodhound 從 HTTP API 或 SAP RFC 的欄位變更出發，逐跳列出有影響、待確認與已排除的下游路徑，附版本、理由與原始碼證據。',
    'a11y.skip': '跳至主要內容',
    'nav.toggle': '開啟主導覽',
    'nav.brandAria': 'Bloodhound 首頁',
    'nav.primary': '主要導覽',
    'nav.coreValue': '判定範例',
    'nav.preview': '介面預覽',
    'nav.verdicts': '分析原則',
    'nav.quickstart': '快速試跑',
    'nav.langGroup': '語言切換',
    'nav.demo': '線上展示',
    'hero.title': '找出 API 變更影響的服務與畫面',
    'hero.lead': 'Bloodhound 依部署版本逐跳追蹤 HTTP API 或 SAP RFC 欄位，標出使用欄位的程式碼。',
    'hero.ctaDemo': '開啟線上展示',
    'hero.ctaPreview': '操作預覽',
    'hero.artAlt': 'Bloodhound 尋血獵犬追蹤系統連線插畫',
    'hero.diagramTitle': '逐跳路徑示意',
    'hero.diagramAria': '從上游操作分流至下游服務與 API，再匯入前端功能的影響追查流向圖',
    'diag.origin': '上游操作',
    'diag.service': '下游服務',
    'diag.api': 'API',
    'diag.screen': '前端功能',
    'cv.heading': '訂單金額改為含稅，哪些地方要檢查？',
    'edit': '變更案',
    'report': '影響報告',
    'graph': '架構探索',
    'synthetic': '互動展示 · 合成資料',
    'edit.tip': '選擇案例或編輯欄位，再按「開始分析」。',
    'report.tip': '依判定篩選路徑，點選證據查看原始碼。',
    'graph.tip': '選取 API 查看呼叫端與被呼叫端。',
    'wb.openDemo': '完整展示',
    'wb.toastCopied': '已複製{label}',
    'wb.toastCopyFallback': '瀏覽器不支援自動複製，請手動選取文字',
    'cap.heading': 'Bloodhound 如何判定影響？',
    'cap.legendAria': '三種判定說明',
    'cap.vAffectedTitle': '有影響',
    'cap.vAffectedDesc': '帳單服務仍會加稅，結帳金額可能重複計稅。',
    'cap.vUnknownTitle': '待確認',
    'cap.vUnknownDesc': '稽核服務執行時才決定讀取哪些欄位，需確認是否讀取金額。',
    'cap.vExcludedTitle': '已排除',
    'cap.vExcludedDesc': '原始碼顯示狀態 API 忽略金額，只回傳訂單狀態。',
    'cap.c1Title': '欄位用途',
    'cap.c1Desc': '追查改名、計算與轉傳。程式碼足以證明不受影響才排除，證據不足則待確認。',
    'cap.c2Title': '版本範圍',
    'cap.c2Desc': '依部署時間或指定的 Git 版本分析，報告會標出版本缺口。',
    'cap.c3Title': '選用 AI 判讀',
    'cap.c3Desc': '報告儲存後，AI 可建議查證步驟，無法改寫判定。',
    'cap.c4Title': '讀取權限',
    'cap.c4Desc': '正式站每次開啟報告或查看原始碼證據時，都會重新檢查讀取權限。',
    'qs.heading': '快速試跑',
    'qs.desc': '使用 Go 1.26 以上版本在本機試跑合成案例。',
    'qs.shell': '終端機',
    'qs.copyBtn': '複製指令',
    'qs.copyLabel': '試跑指令',
    'qs.docsTitle': '專案文件',
    'qs.d1Title': '使用指南',
    'qs.d2Title': '部署設定指南',
    'qs.d3Title': '服務索引 CI/CD 範例',
    'qs.d4Title': '介面設計規範',
    'footer.navAria': '頁尾連結',
    'footer.demo': '線上展示',
    'footer.repo': 'GitHub 儲存庫',
    'footer.spec': '產品規格',
    'footer.license': '授權條款',
  }
};

let currentLocale = 'en';
try {
  const saved = localStorage.getItem(LOCALE_KEY);
  if (saved === 'en' || saved === 'zh-TW') currentLocale = saved;
} catch {
  // Ignore storage access errors.
}

function t(key, vars = {}) {
  const dict = I18N[currentLocale] || I18N.en;
  let value = dict[key] ?? I18N.en[key] ?? key;
  for (const [k, v] of Object.entries(vars)) {
    value = value.replaceAll(`{${k}}`, String(v));
  }
  return value;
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

/* Responsive Topbar Navigation (DESIGN.md 960px breakpoint) */
const headerBar = $('header-bar');
const headerCta = $('header-cta');
const navToggle = $('nav-toggle');
const siteNav = $('site-nav');
const narrow = matchMedia('(max-width: 960px)');

function syncNav() {
  const isNarrow = narrow.matches;
  siteNav.hidden = isNarrow;
  navToggle.setAttribute('aria-expanded', 'false');
  if (isNarrow) {
    if (!siteNav.contains(headerCta)) siteNav.append(headerCta);
  } else {
    if (!headerBar.contains(headerCta) || headerCta.parentElement !== headerBar) headerBar.append(headerCta);
  }
}
syncNav();
narrow.addEventListener('change', syncNav);

navToggle.addEventListener('click', () => {
  const expanded = navToggle.getAttribute('aria-expanded') === 'true';
  navToggle.setAttribute('aria-expanded', String(!expanded));
  siteNav.hidden = expanded;
  if (!expanded) siteNav.querySelector('a')?.focus();
});

siteNav.addEventListener('click', event => {
  if (narrow.matches && event.target.closest('a')) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
  }
});

document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && narrow.matches && !siteNav.hidden) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
    navToggle.focus();
  }
});

document.addEventListener('click', event => {
  if (narrow.matches && !siteNav.hidden && !navToggle.contains(event.target) && !siteNav.contains(event.target)) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
  }
});

/* Quick Start Copy */
$('copy-quickstart').addEventListener('click', () => {
  copyText($('qs-code').textContent.trim(), t('qs.copyLabel'));
});

/* Bilingual Locale Switcher */
function applyLocale(locale, persist = true) {
  currentLocale = locale === 'zh-TW' ? 'zh-TW' : 'en';
  if (persist) {
    try {
      localStorage.setItem(LOCALE_KEY, currentLocale);
    } catch {
      // Ignore storage errors.
    }
  }

  document.documentElement.lang = currentLocale === 'zh-TW' ? 'zh-Hant-TW' : 'en';
  document.title = t('meta.title');
  const metaDesc = document.querySelector('meta[name="description"]');
  if (metaDesc) metaDesc.setAttribute('content', t('meta.desc'));

  for (const btn of document.querySelectorAll('.locale-btn[data-locale]')) {
    const active = btn.dataset.locale === currentLocale;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-pressed', String(active));
  }

  for (const el of document.querySelectorAll('[data-i18n]')) {
    el.textContent = t(el.dataset.i18n);
  }
  for (const el of document.querySelectorAll('[data-i18n-aria]')) {
    el.setAttribute('aria-label', t(el.dataset.i18nAria));
  }
  for (const el of document.querySelectorAll('[data-i18n-alt]')) {
    el.setAttribute('alt', t(el.dataset.i18nAlt));
  }

  $('diag-node-origin').textContent = t('diag.origin');
  $('diag-node-service').textContent = t('diag.service');
  $('diag-node-api').textContent = t('diag.api');
  $('diag-node-screen').textContent = t('diag.screen');

  updateLabels();
}

for (const btn of document.querySelectorAll('.locale-btn[data-locale]')) {
  btn.addEventListener('click', () => {
    if (btn.dataset.locale !== currentLocale) applyLocale(btn.dataset.locale);
  });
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
  if (!frame.hasAttribute('src')) frame.src = frame.dataset.src;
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
applyLocale(currentLocale, false);
if (location.hash === '#explorer') followAnchor();
else selectTab(tabs[0]);
