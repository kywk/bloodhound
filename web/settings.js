import { $, api, button, el, error, modeOptions, toast } from './ui.js';
import { modes } from './terms.js';

// Only enabled providers participate in validation or the full settings update.
let catalog, providers = [];
let settingsEpoch = 0;

function refreshDefaults(value = $('default-mode').value) {
  const enabled = providers.filter(p => p.enabled.checked).map(p => p.mode);
  modeOptions($('default-mode'), enabled, value);
}

function providerEditor(mode, config) {
  const enabled = el('input');
  enabled.type = 'checkbox';
  enabled.checked = !!config;
  const fields = el('fieldset', 'provider-fields stack');
  const panel = el('section', 'provider', el('label', 'provider-head', enabled, modes[mode]), fields);
  const inputs = {};
  function input(name, label, placeholder, type = 'text', required = true) {
    const node = el('input');
    node.type = type;
    node.required = required;
    node.autocomplete = 'off';
    node.spellcheck = false;
    node.placeholder = placeholder;
    node.value = config?.[name] ?? (name === 'timeout' ? 60 : '');
    inputs[name] = node;
    return el('label', '', label, node);
  }
  fields.append(input('url', mode === 'a2a' ? 'A2A HTTP+JSON 基底網址（含版本）' : '服務根網址（省略 /v1）', 'https://…', 'url'));
  if (mode === 'llm') fields.append(input('model', '模型', '模型名稱'));
  if (mode === 'corgi') {
    fields.append(el('div', 'pair', input('project', 'Project 正式 ID', 'prj_…'), input('alias', 'Agent 別名', '發布別名')));
  }
  fields.append(el('div', 'pair',
    input('keyEnv', '金鑰環境變數', 'API_KEY', 'text', mode === 'corgi'),
    input('timeout', '逾時秒數', '60', 'number')));
  inputs.keyEnv.pattern = '[A-Za-z_][A-Za-z0-9_]*';
  inputs.keyEnv.title = '請填環境變數名稱，不可輸入金鑰內容';
  inputs.timeout.min = '1';
  inputs.timeout.max = '3600';
  if (!inputs.timeout.valueAsNumber) inputs.timeout.value = '60';
  inputs.timeout.step = '1';
  const note = el('span', 'hint');
  note.setAttribute('role', 'status');
  const test = button('outline', '測試連線', async () => {
    if (Object.values(inputs).some(node => !node.reportValidity())) return;
    const payload = read();
    test.disabled = true;
    note.textContent = '測試中…';
    try {
      const result = await api('settings/test', payload);
      if (JSON.stringify(payload) === JSON.stringify(read())) {
        note.textContent = result.message || (result.ok === false ? '連線失敗' : '連線成功');
      }
    } catch (err) {
      if (JSON.stringify(payload) === JSON.stringify(read())) note.textContent = err.message;
    } finally {
      test.disabled = false;
    }
  });
  fields.append(el('div', 'test-row', test, note));
  test.disabled = catalog.demo;
  fields.oninput = () => { note.textContent = ''; };
  function read() {
    const data = { mode };
    for (const [key, node] of Object.entries(inputs)) data[key] = key === 'timeout' ? node.valueAsNumber : node.value.trim();
    return data;
  }
  function toggle() {
    fields.hidden = fields.disabled = !enabled.checked;
  }
  enabled.onchange = () => { toggle(); refreshDefaults(); };
  toggle();
  $('providers').append(panel);
  return { mode, enabled, read };
}

export async function openSettings(activeCatalog) {
  catalog = activeCatalog;
  const epoch = ++settingsEpoch;
  const load = async () => {
    error('settings-error');
    $('save').disabled = true;
    $('default-mode').replaceChildren();
    $('providers').replaceChildren('讀取中…');
    try {
      const data = await api('settings');
      if (epoch !== settingsEpoch) return;
      $('providers').replaceChildren();
      providers = ['llm', 'a2a', 'corgi'].map(mode =>
        providerEditor(mode, data.providers?.find(p => p.mode === mode)));
      refreshDefaults(data.defaultMode);
      $('demo-settings').hidden = !catalog.demo;
      $('save').disabled = catalog.demo;
    } catch (err) {
      if (epoch !== settingsEpoch) return;
      $('providers').replaceChildren();
      error('settings-error', err.message, load);
    }
  };
  $('settings').showModal();
  await load();
}
$('settings').onclose = () => {
  settingsEpoch++;
  $('settings-form').querySelector('.modal-body').inert = false;
  $('providers').replaceChildren();
  providers = [];
  catalog = null;
};
$('settings-form').onsubmit = async event => {
  event.preventDefault();
  if ($('save').disabled) return;
  const epoch = settingsEpoch;
  const data = {
    defaultMode: $('default-mode').value,
    providers: providers.filter(p => p.enabled.checked).map(p => p.read())
  };
  $('save').disabled = true;
  $('settings-form').querySelector('.modal-body').inert = true;
  error('settings-error');
  try {
    await api('settings', data, 'PUT');
    if (epoch !== settingsEpoch) return;
    catalog.modes = data.providers.map(p => p.mode);
    catalog.defaultMode = data.defaultMode;
    modeOptions($('mode'), catalog.modes, catalog.defaultMode);
    $('mode').disabled = !catalog.modes.length;
    $('settings').close();
    toast('已儲存 AI 設定');
  } catch (err) {
    if (epoch !== settingsEpoch) return;
    $('save').disabled = false;
    error('settings-error', err.message);
    $('settings-error').scrollIntoView({ block: 'nearest' });
  } finally {
    if (epoch === settingsEpoch) $('settings-form').querySelector('.modal-body').inert = false;
  }
};
