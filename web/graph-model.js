// Pure functions over one /api/graph response. Nothing here touches the DOM.
export const LIMITS = { nodes: 300, links: 1000, depth: 8 };

const count = (map, key, n = 1) => map.set(key, (map.get(key) || 0) + n);

export function buildModel(data) {
  const operations = data.nodes.map((node, index) => ({
    ...node, index, key: node.id + '@' + node.version, out: [], in: [], callers: 0, callees: 0,
    text: [node.id, node.name, node.service, node.module, node.version].filter(Boolean).join(' ').toLowerCase()
  }));
  const copies = new Map();
  for (const op of operations) count(copies, op.id);
  for (const op of operations) op.parallel = copies.get(op.id) > 1;
  const links = data.links.map(link => ({
    ...link, caller: operations[link.caller], callee: operations[link.callee]
  }));
  for (const link of links) {
    link.caller.out.push(link);
    link.callee.in.push(link);
    // The server returns one link per pair, so each counts one distinct peer.
    if (link.caller !== link.callee) {
      link.caller.callees++;
      link.callee.callers++;
    }
  }
  const services = new Map();
  for (const op of operations) {
    if (!services.has(op.service)) services.set(op.service, []);
    services.get(op.service).push(op);
  }
  return { operations, links, services, overview: overview(services, links) };
}

export function findOperation(model, id, version) {
  return model.operations.find(op => op.id === id && (!version || op.version === version));
}

export function searchOperations(model, { query = '', service = '', protocol = '', sort = 'name' }) {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found = model.operations.filter(op => (!service || op.service === service) &&
    (!protocol || op.protocol === protocol) && terms.every(term => op.text.includes(term)));
  // The response is already sorted by service and name, and sorting is stable.
  return sort === 'name' ? found : found.sort((a, b) => b[sort] - a[sort]);
}

// Every view has the same shape, so the graph and the list show the same items.
// Levels run from callers (negative) to callees (positive).
function view(levels, links, { depth = false, size = false } = {}) {
  const nodes = [...levels].map(([item, level]) => ({ key: item.key, item, level }));
  const rank = link => Math.max(Math.abs(levels.get(link.caller)), Math.abs(levels.get(link.callee)));
  const kept = links.length > LIMITS.links
    ? links.toSorted((a, b) => rank(a) - rank(b)).slice(0, LIMITS.links) : links;
  return { nodes, links: kept, depthLimited: depth, sizeLimited: size || kept.length < links.length };
}

// Callers and callees are two separate walks. Turning around on the way would
// pull in every unrelated API that shares a provider.
export function walk(model, start, direction, depth) {
  const levels = new Map([[start, 0]]);
  const sides = [];
  if (direction !== 'callers') sides.push({ sign: 1, seen: new Set([start]), edge: [start] });
  if (direction !== 'callees') sides.push({ sign: -1, seen: new Set([start]), edge: [start] });
  const peers = (op, sign) => (sign > 0 ? op.out.map(l => l.callee) : op.in.map(l => l.caller));
  let size = false;
  for (let step = 1; step <= depth; step++) {
    for (const side of sides) {
      const next = [];
      for (const op of side.edge) {
        for (const peer of peers(op, side.sign)) {
          if (side.seen.has(peer)) continue;
          if (!levels.has(peer)) {
            if (levels.size >= LIMITS.nodes) {
              size = true;
              continue;
            }
            levels.set(peer, side.sign * step);
          }
          side.seen.add(peer);
          next.push(peer);
        }
      }
      side.edge = next;
    }
  }
  const more = sides.some(side => side.edge.some(op => peers(op, side.sign).some(peer => !levels.has(peer))));
  const links = [];
  for (const op of levels.keys()) links.push(...op.out.filter(link => levels.has(link.callee)));
  return view(levels, links, { depth: more && !size, size });
}

function overview(services, links) {
  const items = new Map([...services].map(([name, operations]) =>
    [name, { key: 'service:' + name, service: name, name, operations, internal: 0, out: [], in: [] }]));
  const pairs = new Map();
  for (const link of links) {
    const caller = items.get(link.caller.service);
    const callee = items.get(link.callee.service);
    if (caller === callee) {
      caller.internal++;
      continue;
    }
    const key = JSON.stringify([caller.name, callee.name]);
    let pair = pairs.get(key);
    if (!pair) {
      pair = { caller, callee, basis: 'inferred', count: 0 };
      pairs.set(key, pair);
      caller.out.push(pair);
      callee.in.push(pair);
    }
    pair.count++;
    if (link.basis === 'call') pair.basis = 'call';
  }
  return items;
}

export function overviewView(model) {
  const all = [...model.overview.values()];
  const shown = all.length > LIMITS.nodes
    ? all.toSorted((a, b) => b.in.length + b.out.length - a.in.length - a.out.length).slice(0, LIMITS.nodes) : all;
  // Push every callee one layer past its callers. The bound also ends cycles.
  const levels = new Map(shown.map(item => [item, 0]));
  const links = shown.flatMap(item => item.out.filter(link => levels.has(link.callee)));
  for (let pass = 0; pass < 6; pass++) {
    for (const { caller, callee } of links) {
      levels.set(callee, Math.min(6, Math.max(levels.get(callee), levels.get(caller) + 1)));
    }
  }
  const middle = Math.max(0, ...levels.values()) / 2;
  for (const [item, level] of levels) levels.set(item, level - middle);
  return view(levels, links, { size: shown.length < all.length });
}

export function serviceView(model, name) {
  const levels = new Map();
  let size = false;
  const add = (op, level) => {
    if (levels.has(op)) return;
    if (levels.size < LIMITS.nodes) levels.set(op, level);
    else size = true;
  };
  const own = model.services.get(name).toSorted((a, b) => b.callers + b.callees - a.callers - a.callees);
  for (const op of own) add(op, 0);
  for (const op of own) {
    for (const link of op.in) add(link.caller, -1);
    for (const link of op.out) add(link.callee, 1);
  }
  const links = [...levels.keys()].flatMap(op => op.out.filter(link => levels.has(link.callee) &&
    (link.caller.service === name || link.callee.service === name)));
  return view(levels, links, { size });
}

export function readState(search) {
  const params = new URLSearchParams(search);
  const state = {
    environment: params.get('environment') || '', at: params.get('at') || '', versions: undefined,
    service: params.get('service') || '', focus: params.get('focus') || '', version: params.get('version') || '',
    direction: ['callers', 'callees'].includes(params.get('direction')) ? params.get('direction') : 'both',
    depth: Math.min(LIMITS.depth, Math.max(1, Math.trunc(Number(params.get('depth'))) || 3)),
    view: ['graph', 'list'].includes(params.get('view')) ? params.get('view') : ''
  };
  // Leave malformed pins to the server, which rejects them with a reason.
  if (params.get('versions')) state.versions = params.get('versions');
  return state;
}

export function writeState(state) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(state)) {
    const standard = !value || (key === 'direction' && value === 'both') || (key === 'depth' && value === 3);
    if (!standard) params.set(key, value);
  }
  return params.toString();
}
