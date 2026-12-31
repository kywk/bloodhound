import { t } from './i18n.js';

// Labels shared by the editor, the report and its text summary, in the
// interface language. The keys are the values sent to the server.
const labels = (group, codes) => Object.defineProperties({}, Object.fromEntries(
  codes.map(code => [code, { enumerable: true, get: () => t(group + '.' + code) }])));

export const directions = labels('direction', ['input', 'output', 'changing', 'tables']);
export const kinds = labels('kind', ['semantic_change', 'add', 'remove', 'type_change', 'add_enum_value', 'retire']);
export const modes = labels('mode', ['off', 'llm', 'a2a', 'corgi']);
export const verdicts = labels('verdict', ['affected', 'unknown', 'excluded']);
