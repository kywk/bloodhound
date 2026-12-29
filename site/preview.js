// Only the homepage supplies data-view. Keep the standalone demo intact.
const frame = window.frameElement;
if (frame?.dataset.view) {
  const style = document.createElement('style');
  style.textContent = `
    .top { display: none }
    body { --bar: 0px; --gutter: 12px }
    body main { padding: 12px }
    body[data-view="edit"] #intro[hidden] { display: block !important }
    body[data-view="edit"] :is(#report, .report-head, #back-to-case),
    body[data-view="report"] aside { display: none !important }
    body[data-view="report"] main { grid-template-columns: minmax(0, 1fr) }
    @media (max-width: 360px) {
      body main { padding: 0 }
      .editor, .content, main > section.directory, main > section.detail { padding-inline: 8px }
    }
  `;
  document.head.append(style);
  if (document.getElementById('case')) connectWorkbench(frame);
}

function connectWorkbench(frame) {
  const byId = id => document.getElementById(id);
  const run = byId('run');
  const report = byId('report');
  // A new example or field edit invalidates the last result. Keep filters otherwise.
  let dirty = false;
  byId('case').addEventListener('input', () => { dirty = true; });
  byId('examples').addEventListener('click', () => { dirty = true; });
  function request(view) {
    frame.dataset.view = view;
    frame.dispatchEvent(new Event('viewrequest'));
  }
  function showView() {
    document.body.dataset.view = frame.dataset.view;
    window.scrollTo(0, 0);
    if (frame.dataset.view === 'report' && (dirty || report.hidden) && !run.disabled) {
      dirty = false;
      run.click();
    }
  }
  // The real app loads the catalog asynchronously and enables Run when ready.
  new MutationObserver(() => {
    if (frame.dataset.view !== 'report') return;
    if (!byId('case-error').hidden || !byId('catalog-error').hidden) request('edit');
    else if (!run.disabled && report.hidden) showView();
  }).observe(run, { attributes: true, attributeFilter: ['disabled'] });
  new MutationObserver(() => {
    if (!report.hidden) dirty = false;
    if (!report.hidden && frame.dataset.view !== 'report') {
      request('report');
      byId('report-title').focus({ preventScroll: true });
    }
    else if (report.hidden && !run.disabled) request('edit');
  }).observe(report, { attributes: true, attributeFilter: ['hidden'] });
  for (const id of ['reuse', 'back-to-case']) byId(id).addEventListener('click', () => request('edit'));
  frame.addEventListener('previewchange', showView);
  showView();
}
