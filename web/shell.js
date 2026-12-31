const header = document.querySelector('.top');
const exploring = header.dataset.page === 'explore';
const icon = path => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>`;
const title = exploring ? '架構探索' : '影響分析工作台';

header.innerHTML = `
  <div class="bar">
    <button id="nav-toggle" aria-label="主要功能" aria-expanded="false" aria-controls="pages">
      ${icon('M3 5h18M3 12h18M3 19h18')}
    </button>
    <a class="brand" href="/"><img src="/brand/mark.svg" width="38" height="38" alt="">Bloodhound</a>
    <nav id="pages" aria-label="主要功能">
      <a href="/" ${exploring ? '' : 'aria-current="page"'}>${icon('M4 3v17h17M9 15v-4m5 4V5m5 10V8')}影響分析</a>
      <a id="explore" href="/explore.html" ${exploring ? 'aria-current="page"' : ''}>
        ${icon('M9 3h6v6H9zM3 15h6v6H3zm12 0h6v6h-6zM12 9v3m-6 3v-3h12v3')}架構探索
      </a>
    </nav>
    <button id="more" aria-expanded="false" aria-controls="account" aria-label="更多功能" title="更多功能">
      <span id="avatar" aria-hidden="true">…</span><span id="user"></span>${icon('m6 9 6 6 6-6')}
    </button>
    <div id="account" hidden>
      <small>工作區</small><strong id="project"></strong>
      <small>站點帳號</small><strong id="identity"></strong>
      ${exploring ? '' : '<button id="admin" hidden><svg class="icon" aria-hidden="true"><use href="#i-sliders"/></svg>AI 設定</button>'}
    </div>
  </div>
  <div class="context">
    <span id="workspace-name">分析工具</span>${icon('m9 6 6 6-6 6')}
    <span>${exploring ? '架構探索' : '影響分析'}</span>
    <span id="demo" class="ds-status" data-tone="accent" hidden>示範環境</span>
  </div>
  <div class="ds-head"><h1 class="ds-title">${title}</h1></div>`;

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
    <div class="poster">
      <img src="/brand/login-art.webp" width="1536" height="1024" alt="">
      <strong>Bloodhound</strong>API 變更影響分析
    </div>
    <div class="access">
      <h1>企業驗證入口</h1>
      <div>${icon('M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6')}
        <strong>由站點代理驗證身分</strong>
        <p>請先登入企業站點，再回到此頁重新驗證。</p>
      </div>
      <button>重新驗證身分</button>
      <p>若仍無法進入，請聯絡站點管理員確認專案權限。</p>
    </div>`;
  header.hidden = document.querySelector('main').hidden = true;
  document.body.prepend(entry);
  const retry = entry.querySelector('button');
  retry.onclick = () => location.reload();
  retry.focus();
}
