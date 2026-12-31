import { $, api, button, el, error, modeOptions, reason, toast } from './ui.js';
import { setAttr, setText, t } from './i18n.js';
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
  const panel = el('section', 'provider', el('label', 'provider-head', enabled, () => modes[mode]), fields);
  const inputs = {};
  // Labels and placeholders are text keys. A placeholder that is an example stays as given.
  function input(name, label, placeholder, type = 'text', required = true) {
    const node = el('input');
    node.type = type;
    node.required = required;
    node.autocomplete = 'off';
    node.spellcheck = false;
    setAttr(node, 'placeholder', () => t(placeholder));
    node.value = config?.[name] ?? (name === 'timeout' ? 60 : '');
    inputs[name] = node;
    return el('label', '', () => t(label), node);
  }
  fields.append(input('url', mode === 'a2a' ? 'settings.a2aUrl' : 'settings.url', 'https://…', 'url'));
  if (mode === 'llm') fields.append(input('model', 'settings.model', 'settings.modelPlaceholder'));
  if (mode === 'corgi') {
    fields.append(el('div', 'pair', input('project', 'settings.project', 'prj_…'), input('alias', 'settings.alias', 'settings.aliasPlaceholder')));
  }
  fields.append(el('div', 'pair',
    input('keyEnv', 'settings.keyEnv', 'API_KEY', 'text', mode === 'corgi'),
    input('timeout', 'settings.timeout', '60', 'number')));
  inputs.keyEnv.pattern = '[A-Za-z_][A-Za-z0-9_]*';
  setAttr(inputs.keyEnv, 'title', () => t('settings.keyEnvHint'));
  inputs.timeout.min = '1';
  inputs.timeout.max = '3600';
  if (!inputs.timeout.valueAsNumber) inputs.timeout.value = '60';
  inputs.timeout.step = '1';
  const note = el('span', 'hint');
  note.setAttribute('role', 'status');
  const test = button('outline', () => t('settings.test'), async () => {
    if (Object.values(inputs).some(node => !node.reportValidity())) return;
    const payload = read();
    test.disabled = true;
    setText(note, () => t('settings.testing'));
    try {
      const result = await api('settings/test', payload);
      if (JSON.stringify(payload) === JSON.stringify(read())) {
        setText(note, result.message || (() => t(result.ok === false ? 'settings.testFailed' : 'settings.testDone')));
      }
    } catch (err) {
      if (JSON.stringify(payload) === JSON.stringify(read())) setText(note, reason(err));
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
    setText($('providers'), () => t('report.state.loading'));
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
      error('settings-error', reason(err), load);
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
    toast(() => t('settings.saved'));
  } catch (err) {
    if (epoch !== settingsEpoch) return;
    $('save').disabled = false;
    error('settings-error', reason(err));
    $('settings-error').scrollIntoView({ block: 'nearest' });
  } finally {
    if (epoch === settingsEpoch) $('settings-form').querySelector('.modal-body').inert = false;
  }
};
