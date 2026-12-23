import { $, error } from './ui.js';

const service = $('pin-service');
const version = $('pin-version');
const versions = $('versions');

function readPins() {
  const pins = JSON.parse(versions.value.trim() || '{}');
  if (!pins || typeof pins !== 'object' || Array.isArray(pins) ||
      Object.entries(pins).some(([key, values]) => !key.trim() || !Array.isArray(values) ||
        !values.length || values.some(v => typeof v !== 'string' || !v.trim()))) {
    throw new Error();
  }
  return pins;
}

function updateSummary() {
  error('scope-error');
  try {
    const entries = Object.values(readPins());
    $('pin-summary').textContent = entries.length
      ? '已指定 ' + entries.length + ' 個服務，共 ' + entries.reduce((n, list) => n + list.length, 0) + ' 個版本。'
      : '未指定版本的服務會依部署時間查詢。';
  } catch {
    $('pin-summary').textContent = '版本清單尚未填寫完整。';
  }
}

function writePins(pins) {
  service.value = version.value = '';
  versions.value = pins ? JSON.stringify(pins, null, 2) : '';
  updateSummary();
}

function collectPins(adding) {
  let pins;
  try {
    pins = readPins();
  } catch {
    error('scope-error', '請填入有效的 JSON 物件，每個服務至少需有一個版本字串。');
    versions.focus();
    return;
  }
  const key = service.value.trim();
  const value = version.value.trim();
  if (!adding && !key && !value) return pins;
  if (!key || !value) {
    error('scope-error', '請同時填寫服務名稱與候選版本。');
    (key ? version : service).focus();
    return;
  }
  const existing = Object.hasOwn(pins, key) ? pins[key] : [];
  return { ...pins, [key]: [...new Set([...existing, value])] };
}

versions.oninput = updateSummary;
$('pin-add').onclick = () => {
  const pins = collectPins(true);
  if (pins) {
    writePins(pins);
    service.oninput();
    service.focus();
  }
};
$('latest').onclick = () => {
  $('at').value = '';
  writePins();
};

export function openScope(scope, operations, apply) {
  const at = scope.at && new Date(scope.at);
  $('at').value = at ? new Date(at - at.getTimezoneOffset() * 60000).toISOString().slice(0, 19) : '';
  writePins(scope.versions);
  const services = [...new Set(operations.map(op => op.service))].sort();
  service.oninput = () => {
    const term = service.value.toLowerCase();
    const list = services.filter(name => name.toLowerCase().includes(term)).slice(0, 20);
    $('pin-services').replaceChildren(...list.map(name => new Option(name, name)));
  };
  service.oninput();
  $('scope-form').onsubmit = event => {
    event.preventDefault();
    const pins = collectPins(false);
    if (!pins) return;
    const next = { environment: scope.environment };
    if ($('at').value) next.at = new Date($('at').value).toISOString();
    if (Object.keys(pins).length) next.versions = pins;
    $('scope').close();
    apply(next);
  };
  $('scope').showModal();
}
