import { $, arrowKeys, button, clearFilters, el, options, pagedList, reason } from './ui.js';
import { setText, t } from './i18n.js';

// Dialogs for choosing an upstream operation and one of its contract fields.
let choice, matches = [], timer, pending;

function protocolTag(label) {
  const tag = el('span', 'ds-status', label);
  tag.dataset.tone = 'accent';
  return tag;
}

export function operationLabel(op) {
  const protocol = op.protocol === 'sap' ? 'SAP ' + (op.module || 'RFC') : 'HTTP';
  return el('span', 'op-label',
    el('span', 'op-meta', protocolTag(protocol), op.service),
    el('strong', 'mono', op.name),
    el('span', 'mono hint', op.version));
}

function showMatches() {
  const mod = $('module');
  const protocol = $('protocol').value;
  mod.disabled = protocol === 'http';
  const module = mod.disabled ? '' : mod.value;
  const list = matches.filter(op => (!protocol || op.protocol === protocol) &&
    (!module || (op.protocol === 'sap' && op.module === module)));
  setText($('matches'), () => (list.length ? t('case.picker.count', { count: list.length }) : t('case.picker.none')));
  const filtered = $('query').value.trim() || protocol || module;
  const empty = !list.length && filtered
    ? clearFilters([$('query'), $('protocol'), mod], search) : null;
  pagedList($('results'), $('results-pages'), list, op => {
    const b = button('result', operationLabel(op), () => {
      choice.onPick(op);
      $('picker').close();
    });
    b.setAttribute('aria-pressed', choice.isCurrent(op));
    return b;
  }, { empty });
}

function cancelSearch() {
  clearTimeout(timer);
  pending?.abort();
}

function search() {
  cancelSearch();
  const query = $('query').value.trim();
  if (!query) {
    matches = choice.operations;
    showMatches();
    return;
  }
  matches = [];
  $('results').replaceChildren();
  $('results-pages').hidden = true;
  setText($('matches'), () => t('case.picker.searching'));
  pending = new AbortController();
  const { signal } = pending;
  timer = setTimeout(async () => {
    try {
      const found = await choice.search(query, signal);
      if (signal.aborted) return;
      matches = found;
      showMatches();
    } catch (err) {
      if (!signal.aborted) $('matches').replaceChildren(el('span', '', reason(err)), ' ', button('link', () => t('common.retry'), search));
    }
  }, 250);
}

// search(query, signal) must keep the scope of the catalog on screen.
export function openPicker(next) {
  choice = next;
  $('query').value = $('protocol').value = '';
  cancelSearch();
  matches = choice.operations;
  const modules = new Set(matches.filter(op => op.protocol === 'sap' && op.module).map(op => op.module));
  options($('module'), Object.fromEntries([['', () => t('case.picker.modules')], ...[...modules].map(m => [m, m])]), '');
  showMatches();
  $('picker').showModal();
}

$('protocol').onchange = $('module').onchange = showMatches;
$('picker').onclose = cancelSearch;
$('query').oninput = search;
arrowKeys($('query'), $('results'));
arrowKeys($('field-query'), $('field-results'));

export function openFieldPicker({ fields, describe, isCurrent, onPick }) {
  const query = $('field-query');
  query.value = '';
  query.oninput = () => {
    const term = query.value.toLowerCase().trim();
    const filtered = fields.filter(f => (f.path + ' ' + describe(f)).toLowerCase().includes(term));
    pagedList($('field-results'), $('field-results-pages'), filtered, f => {
      const b = button('result', el('span', 'op-label', el('strong', 'mono', f.path), el('span', 'hint', () => describe(f))), () => {
        onPick(f);
        $('field-picker').close();
      });
      b.setAttribute('aria-pressed', isCurrent(f));
      return b;
    }, { empty: () => t('case.fields.none') });
  };
  query.oninput();
  $('field-picker').showModal();
}
