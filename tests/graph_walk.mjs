// Pair with BenchmarkDenseWalk. Exclude model construction and rendering.
import { buildModel, findOperation, walk } from '../web/graph-model.js';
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

// Measure repeated focus changes after loading a catalog, excluding rendering.
const catalog = buildModel({
  nodes: Array.from({ length: 5000 }, (_, i) => ({ id: 'api' + i, version: 'v1', service: 'orders' })),
  links: []
});
const ids = Array.from({ length: 1000 }, (_, i) => 'api' + (4000 + i));
const cpu = [];
for (let i = 0; i < 13; i++) {
  let hits = 0;
  const start = process.cpuUsage();
  for (const id of ids) if (findOperation(catalog, id, 'v1')?.id === id) hits++;
  const elapsed = process.cpuUsage(start);
  assert.equal(hits, ids.length);
  if (i >= 4) cpu.push((elapsed.user + elapsed.system) / 1000);
}
console.log(process.version, '1000 lookups median CPU ms', cpu.sort((a, b) => a - b)[4]);
