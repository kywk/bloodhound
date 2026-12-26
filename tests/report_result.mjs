import assert from 'node:assert/strict';
import { sameResult } from '../web/report-result.js';

const report = {
  ai: { status: 'running' }, gaps: [], stats: { affected: 1000 },
  evidence: [{ id: 'e1', file: 'Demo.java', line: 1, excerpt: 'amount' }],
  paths: Array.from({ length: 2 }, (_, i) => ({
    status: 'affected', reason: '顯示金額', changes: [0],
    hops: Array.from({ length: 2 }, (_, j) => ({
      service: 'demo', operation: 'GET /orders/' + i + '/' + j, version: 'v1',
      field: 'amount', use: '轉傳', evidenceId: 'e1'
    }))
  }))
};
const copy = () => JSON.parse(JSON.stringify(report));
const updated = copy();
updated.ai.status = 'ready';
assert.ok(sameResult(report, updated));
for (const change of [
  r => r.stats.affected--,
  r => r.gaps.push('缺口'),
  r => delete r.evidence[0].excerpt,
  r => r.evidence[0].excerpt = null,
  r => r.paths.reverse(),
  r => r.paths[0].changes = [],
  r => r.paths.at(-1).hops.at(-1).field = 'fee'
]) {
  const changed = copy();
  change(changed);
  assert.ok(!sameResult(report, changed));
}
