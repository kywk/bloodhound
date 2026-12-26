// Pair with BenchmarkDenseWalk. Exclude model construction and rendering.
import { buildModel, walk } from '../web/graph-model.js';
import assert from 'node:assert/strict';

const nodes = Array.from({ length: 300 }, (_, id) => ({ id: String(id), service: 'demo' }));
const links = nodes.flatMap((_, caller) => nodes.map((_, callee) => ({ caller, callee })));
const model = buildModel({ nodes, links });
const samples = [];
for (let i = 0; i < 35; i++) {
  const start = performance.now();
  const result = walk(model, model.operations[0], 'both', 3);
  const elapsed = performance.now() - start;
  assert.equal(result.links.length, 1000);
  assert.equal(result.sizeLimited, true);
  if (i >= 4) samples.push(elapsed);
}
console.log(process.version, 'dense walk median ms', samples.sort((a, b) => a - b)[15]);
