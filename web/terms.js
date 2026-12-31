import { server, t } from './i18n.js';

// Labels shared by the editor, the report and its text summary, in the
// interface language. The keys are the values sent to the server.
const labels = (group, codes) => Object.defineProperties({}, Object.fromEntries(
  codes.map(code => [code, { enumerable: true, get: () => t('common.' + group + '.' + code) }])));

export const directions = labels('direction', ['input', 'output', 'changing', 'tables']);
export const kinds = labels('kind', ['semantic_change', 'add', 'remove', 'type_change', 'add_enum_value', 'retire']);
export const modes = labels('mode', ['off', 'llm', 'a2a', 'corgi']);
export const verdicts = labels('verdict', ['affected', 'unknown', 'excluded']);

// Sentences in a report. Reports from before the codes keep their own words.
export const reasonOf = path => server({ code: path.reasonCode, params: path.reasonParams }, path.reason);
export const riskOf = path => server({ code: path.riskCode, params: path.riskParams }, path.risk);
export const useOf = hop => server({ code: hop.useCode }, hop.use);
