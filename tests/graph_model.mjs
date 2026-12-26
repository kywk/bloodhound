import assert from 'node:assert/strict';
import { buildInside, buildModel, findOperation, searchOperations, walk } from '../web/graph-model.js';

const model = buildModel({
  nodes: [
    { id: 'a@b', version: 'c', service: 'orders' },
    { id: 'a', version: 'b@c', service: 'orders' },
    { id: 'a', version: 'v2', service: 'orders' },
    { id: 'rfc', version: '1', service: 'sap' }
  ],
  links: [{ caller: 2, callee: 3, sites: [{ file: 'A', line: 4 }, { file: 'B', line: 1 }], siteCount: 3 }]
});
const [other, first, start, rfc] = model.operations;
assert.equal(findOperation(model, 'a'), first);
assert.equal(findOperation(model, 'a', 'v2'), start);
assert.equal(findOperation(model, 'a', 'b@c'), first);
assert.equal(findOperation(model, 'a@b', 'c'), other);
assert.equal(findOperation(model, 'a', 'missing'), undefined);
assert.equal(findOperation(model, 'missing'), undefined);
assert.notEqual(first.key, other.key);
assert.equal(start.parallel, true);
assert.equal(other.parallel, false);
assert.deepEqual(searchOperations(model, { service: 'orders', sort: 'callees' }), [start, other, first]);
assert.deepEqual(model.services.get('orders'), [other, first, start]);
assert.deepEqual(searchOperations(model, { service: 'missing' }), []);

const inside = buildInside(start, {
  entry: 0,
  nodes: ['entry', 'nested', 'unused'].map((name, i) => ({
    name, file: 'A', line: i + 1, endLine: 10 - i
  })),
  links: [{ caller: 1, callee: 0, lines: [3] }, { caller: 0, callee: 1, lines: [2] }]
});
assert.deepEqual([...inside.steps].map(([item, depth]) => [item.name, depth]), [['entry', 1], ['nested', 2]]);
assert.equal(inside.outgoing[0].caller.name, 'nested');
assert.equal(inside.outgoing[0].callee, rfc);
assert.equal(inside.outgoing[0].caller.out.length, 2);
assert.equal(inside.unlocated[0].siteCount, 2);
assert.equal(rfc.in.length, 1);

const wide = buildModel({
  nodes: Array.from({ length: 301 }, (_, id) => ({ id: String(id), service: 'orders' })),
  links: [...Array.from({ length: 300 }, (_, i) => ({ caller: 0, callee: i + 1 })), { caller: 1, callee: 0 }]
});
const limited = walk(wide, wide.operations[0], 'both', 8);
assert.equal(limited.sizeLimited, true);
assert.equal(limited.depthLimited, false);
assert.equal(limited.nodes.length, 300);
assert.equal(limited.links.length, 300);
assert.equal(limited.links.at(-1).caller.index, 1);
