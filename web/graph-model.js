// Pure functions over one /api/graph response. Nothing here touches the DOM.
export const LIMITS = { nodes: 300, links: 1000, depth: 8 };

function groupOperations(operations, field) {
  const groups = new Map();
  for (const op of operations) {
    const key = op[field];
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(op);
  }
  return groups;
}

export function buildModel(data) {
  const operations = data.nodes.map((node, index) => ({
    ...node, index, key: JSON.stringify([node.id, node.version]), out: [], in: [], callers: 0, callees: 0,
    text: [node.id, node.name, node.service, node.module, node.version].filter(Boolean).join(' ').toLowerCase()
  }));
  const byId = groupOperations(operations, 'id');
  const services = groupOperations(operations, 'service');
  for (const op of operations) op.parallel = byId.get(op.id).length > 1;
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
  return { operations, links, byId, services, overview: overview(services, links) };
}

export function findOperation(model, id, version) {
  return model.byId.get(id)?.find(op => !version || op.version === version);
}

export function searchOperations(model, { query = '', service = '', protocol = '', sort = 'name' }) {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
  const candidates = service ? model.services.get(service) || [] : model.operations;
  const found = candidates.filter(op =>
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
  const edges = (op, sign) => sign > 0 ? op.out : op.in;
  const endpoint = (link, sign) => sign > 0 ? link.callee : link.caller;
  let size = false;
  discover: for (let step = 1; step <= depth && levels.size < model.operations.length; step++) {
    for (const side of sides) {
      const next = [];
      for (const op of side.edge) {
        for (const link of edges(op, side.sign)) {
          const peer = endpoint(link, side.sign);
          if (side.seen.has(peer)) continue;
          if (!levels.has(peer)) {
            if (levels.size >= LIMITS.nodes) {
              size = true;
              break discover;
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
  const complete = levels.size === model.operations.length;
  if (complete && model.links.length > LIMITS.links) {
    return view(levels, nearestLinks(levels, depth), { size: true });
  }
  const more = !complete && !size && sides.some(({ edge, sign }) =>
    edge.some(op => edges(op, sign).some(link => !levels.has(endpoint(link, sign)))));
  const links = [];
  for (const op of levels.keys()) {
    for (const link of op.out) {
      if (!levels.has(link.callee)) continue;
      if (links.length === LIMITS.links) {
        return view(levels, nearestLinks(levels, depth), { depth: more, size: true });
      }
      links.push(link);
    }
  }
  return view(levels, links, { depth: more, size });
}

// Only overflowing walks change order. BFS visits callers by distance,
// so replaying each band preserves ties without sorting every link.
function nearestLinks(levels, depth) {
  const links = [];
  for (let band = 0; band <= depth; band++) {
    for (const [op, level] of levels) {
      const distance = Math.abs(level);
      if (distance > band) break;
      for (const link of op.out) {
        const target = levels.get(link.callee);
        if (target === undefined || Math.max(distance, Math.abs(target)) !== band) continue;
        links.push(link);
        if (links.length === LIMITS.links) return links;
      }
    }
  }
  return links;
}

// Turn one /api/graph/internals answer into items, and find the method around
// each outgoing call of the operation. Calls outside every method stay separate.
export function buildInside(start, data) {
  const items = data.nodes.map((node, index) => ({
    ...node, key: 'method:' + index, internal: true, protocol: 'method', service: start.service, version: start.version,
    // Class and method are enough on screen. The detail shows the full name.
    full: node.name, name: node.name.split('::').slice(-2).join('::'), out: [], in: []
  }));
  const entry = items[data.entry];
  const links = data.links.map(({ caller, callee, basis, lines }) => ({
    caller: items[caller], callee: items[callee], basis, siteCount: lines.length,
    sites: lines.map(line => ({ file: items[caller].file, line }))
  }));
  for (const link of links) {
    link.caller.out.push(link);
    link.callee.in.push(link);
  }
  const steps = new Map([[entry, 1]]);
  for (const item of steps.keys()) {
    for (const { callee } of item.out) {
      if (!steps.has(callee)) steps.set(callee, steps.get(item) + 1);
    }
  }
  const around = site => items.filter(item => steps.has(item) && item.file === site.file &&
    item.line <= site.line && site.line <= item.endLine)
    .sort((a, b) => a.endLine - a.line - b.endLine + b.line)[0];
  const outgoing = [], unlocated = [];
  for (const link of start.out) {
    const groups = new Map();
    for (const site of link.sites) {
      const item = around(site);
      if (!groups.has(item)) groups.set(item, []);
      groups.get(item).push(site);
    }
    const rest = groups.get(undefined) || [];
    groups.delete(undefined);
    for (const [caller, sites] of groups) outgoing.push({ ...link, caller, sites, siteCount: sites.length });
    const missing = link.siteCount - link.sites.length + rest.length;
    if (missing || !groups.size) unlocated.push({ ...link, sites: rest, siteCount: missing });
  }
  for (const link of outgoing) link.caller.out.push(link);
  const way = { caller: start, callee: entry, basis: 'entry', sites: [], siteCount: 0 };
  entry.in.unshift(way);
  return { steps, links: [way, ...links], outgoing, unlocated, truncated: data.truncated, gaps: data.gaps };
}

// Methods sit between the start and its callees, which move right to make room.
export function expand(current, start, inside) {
  const deepest = Math.max(...inside.steps.values());
  const step = Math.min(.8, 3.2 / deepest);
  const levels = new Map([[start, 0]]);
  const places = new Map([[start, 0]]);
  let size = false;
  const add = (item, level, place) => {
    if (levels.size >= LIMITS.nodes) {
      size = true;
      return;
    }
    levels.set(item, level);
    places.set(item, place);
  };
  for (const [item, depth] of inside.steps) add(item, depth, depth * step);
  for (const { item, level } of current.nodes) {
    if (item !== start) add(item, level, level > 0 ? level + deepest * step : level);
  }
  const links = [...inside.links, ...inside.outgoing, ...inside.unlocated,
    ...current.links.filter(link => link.caller !== start)]
    .filter(link => levels.has(link.caller) && levels.has(link.callee));
  const result = view(levels, links, { depth: current.depthLimited, size: size || current.sizeLimited });
  for (const node of result.nodes) node.place = places.get(node.item);
  return { ...result, methods: result.nodes.filter(node => node.item.internal).length };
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
