import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { start } from '../web/i18n.js';
import { reportText } from '../web/report-text.js';

const packs = () => start(['common', 'case', 'report'], async name =>
  JSON.parse(readFileSync(new URL('../web/locales/' + name, import.meta.url), 'utf8')));
await packs();

const hop = (service, operation) => ({ service, operation, version: 'v1', field: 'amount', use: '顯示' });
const path = (status, service, reason, risk) => ({ status, reason, risk, changes: [0], hops: [hop('erp', 'Z'), hop(service, 'GET /' + service)] });
const report = {
  id: 'abc', gaps: ['缺少版本'],
  request: { operation: 'sap:Z', version: '1', environment: 'demo', at: '2026-12-25T00:00:00Z',
    changes: [{ kind: 'semantic_change', direction: 'output', field: 'amount', before: '未稅', after: '含稅', example: '105' }, { kind: 'add', direction: 'output', field: 'fee' }] },
  stats: { services: 1, apis: 1, features: 0, affected: 2, unknown: 1, excluded: 1 },
  paths: [path('affected', 'billing', '計算', '重複課稅'), path('affected', 'billing', '驗證', '重複課稅'),
    path('unknown', 'audit', '缺證'), path('excluded', 'status', '未使用')],
  evidence: [{ id: 'e1', excerpt: 'secret source' }]
};
const text = reportText(report);
assert.match(text, /1\. 語意變更 · 輸出 · amount（未稅 → 含稅）\n2\. 新增欄位 · 輸出 · fee\n/);
assert.match(text, /1 個服務、1 支 API、0 個前端功能。路徑有影響 2、待確認 1、已排除 1。/);
// Two paths to one endpoint become one line that keeps both reasons.
assert.match(text, /## 有影響\n- billing · GET \/billing（v1）：計算；驗證\n {2}- 風險：重複課稅\n\n## 待確認\n- audit/);
assert.equal(text.match(/重複課稅/g).length, 1);
assert.match(text, /## 資料缺口\n- 缺少版本\n\n待確認與資料缺口不代表沒有影響/);
assert.ok(!text.includes('secret source') && !text.includes('GET /status'));

const clean = reportText({ ...report, gaps: [], paths: [], stats: { ...report.stats, affected: 0, unknown: 0 } });
assert.ok(!clean.includes('## 有影響') && !clean.includes('不代表沒有影響'));

// The summary follows the interface language. Case values stay as written, and so do the
// sentences of reports from before the codes.
globalThis.window = { dogstackLocale: { value: 'en' }, addEventListener() {} };
await packs();
const english = reportText(report);
assert.match(english, /^# Impact analysis: sap:Z \(1\)\n/);
assert.match(english, /1\. Meaning change · Output · amount \(未稅 → 含稅\)\n2\. Add field · Output · fee\n/);
assert.match(english, /1 service, 1 API, 0 UI features\. Paths: 2 affected, 1 need review, 1 excluded\./);
assert.match(english, /## Affected\n- billing · GET \/billing \(v1\): 計算; 驗證\n {2}- Risk: 重複課稅\n\n## Needs review\n- audit/);

const coded = reportText({
  ...report,
  gapCodes: [{ code: 'gap_version_without_evidence', params: { service: 'audit', version: 'v1' } }],
  paths: [
    { ...report.paths[0], reasonCode: 'value_displayed', riskCode: 'risk_parse_value', riskParams: { after: '含稅' } },
    { ...report.paths[1], reasonCode: 'from_a_newer_server' }
  ]
});
assert.match(coded, /GET \/billing \(v1\): The screen shows this value directly\. Check its content and format; 驗證\n/);
assert.match(coded, / {2}- Risk: Parsing fails on “含稅”/);
assert.match(coded, /## Data gaps\n- Selected version audit@v1 has no usable evidence\n/);
