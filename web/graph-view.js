// A 3D call graph on Canvas 2D. Callers sit to the left, callees to the right.
// It repaints after input, and continuously only while the flow or the orbit runs.
import { t } from './i18n.js';

const TAU = Math.PI * 2;
const LAYER = 230;
const VIEW = { yaw: -.4, pitch: .32 };
const COLORS = { background: '#11161b', focus: '#ffd23f', neutral: '#8290ab', label: '#e4eaf0', strong: '#ffffff' };
const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang TC", "Microsoft JhengHei", sans-serif';
const still = matchMedia('(prefers-reduced-motion: reduce)');

function hash(text) {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return h >>> 0;
}

// X comes from the level. Y and Z settle under a fixed number of steps, starting
// from hashed positions, so the same view always gets the same layout.
function layout(view, pinned) {
  const small = view.nodes.length <= 60;
  const points = view.nodes.map(node => {
    const seed = hash(node.key);
    const angle = (seed & 0xffff) / 0xffff * TAU;
    const part = (seed >>> 16) / 0xffff;
    const own = node.key === pinned;
    return { node, key: node.key, own, degree: 0, x: (node.place ?? node.level) * LAYER + (own ? 0 : (part - .5) * 90),
      y: own ? 0 : Math.sin(angle) * (60 + part * 160), z: own ? 0 : Math.cos(angle) * (40 + part * 90), fy: 0, fz: 0 };
  });
  const byItem = new Map(points.map(p => [p.node.item, p]));
  const lines = view.links.map(link => ({ link, from: byItem.get(link.caller), to: byItem.get(link.callee) }));
  for (const line of lines) {
    line.phase = hash(line.from.key + line.to.key) / 0xffffffff;
    line.from.degree++;
    line.to.degree++;
  }
  // Busier nodes are larger, on a root scale so hubs do not crowd out the rest.
  for (const p of points) p.size = p.own ? 17 : p.node.item.internal ? 6 + Math.min(3, Math.sqrt(p.degree)) : 8 + Math.min(10, 2.2 * Math.sqrt(p.degree));
  const steps = points.length > 120 ? 40 : 90;
  // Small graphs need more room between siblings to stay readable.
  const force = small ? 95000 : 9000;
  for (let step = 0; step < steps; step++) {
    const limit = 40 * (1 - step / steps) + 1;
    for (let i = 0; i < points.length; i++) {
      const a = points[i];
      for (let j = i + 1; j < points.length; j++) {
        const b = points[j];
        const dx = a.x - b.x;
        if (dx > LAYER || dx < -LAYER) continue;
        const dy = a.y - b.y;
        const dz = a.z - b.z;
        const push = force / (dx * dx * .5 + dy * dy + dz * dz + 60);
        const length = Math.sqrt(dy * dy + dz * dz) + .01;
        a.fy += dy / length * push;
        a.fz += dz / length * push;
        b.fy -= dy / length * push;
        b.fz -= dz / length * push;
      }
    }
    for (const { from, to } of lines) {
      const dy = (to.y - from.y) * .03;
      const dz = (to.z - from.z) * .03;
      from.fy += dy;
      from.fz += dz;
      to.fy -= dy;
      to.fz -= dz;
    }
    for (const p of points) {
      const fy = p.fy - p.y * .022;
      const fz = p.fz - p.z * (small ? .075 : .04);
      const scale = Math.min(1, limit / (Math.hypot(fy, fz) + .01));
      if (!p.own) {
        p.y += fy * scale;
        p.z += fz * scale;
      }
      p.fy = p.fz = 0;
    }
  }
  return { points, lines };
}

// Shaded bodies are painted once per shape and color, then stamped for each node.
const sprites = new Map();
const SPRITE = 160;
const BODY = 34;

function outline(context, shape, r) {
  context.beginPath();
  if (shape === 'sap') {
    context.moveTo(0, -r * 1.25);
    context.lineTo(r * 1.15, 0);
    context.lineTo(0, r * 1.25);
    context.lineTo(-r * 1.15, 0);
    context.closePath();
  } else if (shape === 'ui') context.roundRect(-r * .95, -r * .95, r * 1.9, r * 1.9, r * .4);
  else context.arc(0, 0, r, 0, TAU);
}

function sprite(shape, color) {
  const key = shape + color;
  if (sprites.has(key)) return sprites.get(key);
  const image = document.createElement('canvas');
  image.width = image.height = SPRITE;
  const context = image.getContext('2d');
  context.translate(SPRITE / 2, SPRITE / 2);
  const glow = context.createRadialGradient(0, 0, BODY * .7, 0, 0, SPRITE / 2);
  glow.addColorStop(0, color + '70');
  glow.addColorStop(.45, color + '20');
  glow.addColorStop(1, color + '00');
  context.fillStyle = glow;
  context.fillRect(-SPRITE / 2, -SPRITE / 2, SPRITE, SPRITE);
  outline(context, shape, BODY);
  context.fillStyle = color;
  context.fill();
  context.clip();
  const shade = context.createRadialGradient(-BODY * .35, -BODY * .45, 1, 0, 0, BODY * 1.45);
  shade.addColorStop(0, '#ffffffd0');
  shade.addColorStop(.22, '#ffffff50');
  shade.addColorStop(.5, '#ffffff00');
  shade.addColorStop(.62, '#00081800');
  shade.addColorStop(1, '#000818b0');
  context.fillStyle = shade;
  context.fillRect(-SPRITE / 2, -SPRITE / 2, SPRITE, SPRITE);
  if (shape === 'sap') {
    // Two facets make the diamond read as a solid.
    context.fillStyle = '#ffffff22';
    context.beginPath();
    context.moveTo(0, -BODY * 1.25);
    context.lineTo(-BODY * 1.15, 0);
    context.lineTo(0, BODY * .2);
    context.fill();
  }
  sprites.set(key, image);
  return image;
}

// Distant points turn with the camera and make the rotation readable.
const stars = Array.from({ length: 240 }, (_, i) => {
  // Steps of irrational length cover the sphere evenly without visible rows.
  const angle = i * 2.399963 * (1 + (i % 5) * .37);
  const height = i * .754877 % 1 * 2 - 1;
  const ring = Math.sqrt(1 - height * height);
  return { x: Math.cos(angle) * ring, y: height, z: Math.sin(angle) * ring, size: .7 + (i * .569840 % 1) };
});

export function createGraph(canvas, { onSelect, onOpen, onZoom }) {
  const context = canvas.getContext('2d');
  const widths = new Map();
  let scene = { points: [], lines: [] };
  let colors = new Map();
  let focus, selected, hovered, neighbors = new Set();
  let width = 0, height = 0, frame = 0, transition = null, fitted = true;
  const compact = () => height < 250;
  let camera = { ...VIEW, zoom: 1, x: 0, y: 0 };
  let whole = 1, flowing = true, orbiting = false, last = 0;
  let depth = 1000;
  const pointers = new Map();

  const angles = () => ({
    cy: Math.cos(camera.yaw), sy: Math.sin(camera.yaw), cp: Math.cos(camera.pitch), sp: Math.sin(camera.pitch)
  });

  function project() {
    const { cy, sy, cp, sp } = angles();
    for (const p of scene.points) {
      const x = p.x * cy + p.z * sy;
      const z = p.z * cy - p.x * sy;
      const y = p.y * cp - z * sp;
      p.far = z * cp + p.y * sp;
      p.k = depth / Math.max(depth * .2, depth + p.far);
      p.rawX = x * p.k;
      p.rawY = y * p.k;
      p.sx = width / 2 + camera.x + p.rawX * camera.zoom;
      p.sy = height / 2 + camera.y + p.rawY * camera.zoom;
      p.r = p.size * Math.min(1.5, Math.max(.55, p.k)) * Math.min(1.6, Math.max(.45, Math.sqrt(camera.zoom)));
      p.fog = Math.min(1, Math.max(.35, 1 - p.far / depth * .9));
    }
  }

  // Projected positions scale linearly with zoom, so one pass finds the fit.
  function fit() {
    fitted = true;
    camera = { ...camera, zoom: 1, x: 0, y: 0 };
    project();
    if (!scene.points.length || !width) return;
    const xs = scene.points.map(p => p.rawX);
    const ys = scene.points.map(p => p.rawY);
    const [left, right, top, bottom] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    // Reserve space for the heading and legend without squeezing short canvases to a strip.
    // Below 250px the legend has its own row. Leave more room above for the title.
    const verticalMargin = compact() ? 80 : Math.min(230, height * 2 / 3);
    camera.zoom = Math.min(1.9, (width - Math.min(230, width * .35)) / (right - left + 1),
      (height - verticalMargin) / (bottom - top + 1));
    whole = camera.zoom;
    camera.x = -(left + right) / 2 * camera.zoom;
    camera.y = -(top + bottom) / 2 * camera.zoom + (compact() ? 8 : 0);
  }

  const colorOf = p => (p.key === focus ? COLORS.focus : colors.get(p.node.item.service) || COLORS.neutral);
  const shapeOf = p => p.node.item.protocol || 'service';

  function drawStars() {
    const { cy, sy, cp, sp } = angles();
    const reach = Math.max(width, height) * .75;
    context.fillStyle = '#a9bde8';
    for (const star of stars) {
      const z = star.z * cy - star.x * sy;
      const far = z * cp + star.y * sp;
      if (far < 0) continue;
      context.globalAlpha = .12 + far * .32;
      context.fillRect(width / 2 + (star.x * cy + star.z * sy) * reach, height / 2 + (star.y * cp - z * sp) * reach, star.size, star.size);
    }
  }

  function drawLine(line) {
    const { from, to, link } = line;
    const active = selected && (from.key === selected || to.key === selected);
    const color = from.key === focus ? colors.get(from.node.item.service) || COLORS.neutral : colorOf(from);
    line.active = active;
    line.color = color;
    line.path = null;
    line.alpha = (active ? 1 : (!selected || (selected === focus && from.node.item.internal) ? .72 : .38) * Math.min(from.fog, to.fog)) * (from.alpha ?? 1) * (to.alpha ?? 1);
    context.globalAlpha = line.alpha;
    context.strokeStyle = context.fillStyle = color;
    context.lineWidth = active ? 2 : 1.3;
    context.setLineDash(link.basis === 'inferred' ? [7, 6] : []);
    context.beginPath();
    if (from === to) {
      context.arc(from.sx, from.sy - from.r * 1.9, from.r * 1.1, .7 * Math.PI, 2.3 * Math.PI);
      context.stroke();
      return;
    }
    const dx = to.sx - from.sx;
    const dy = to.sy - from.sy;
    if (Math.hypot(dx, dy) < from.r + to.r + 6) return;
    // Every line bends to its own left, so calls in both directions stay apart.
    const mx = (from.sx + to.sx) / 2 + dy * .11;
    const my = (from.sy + to.sy) / 2 - dx * .11;
    const out = Math.hypot(mx - from.sx, my - from.sy);
    const back = Math.hypot(to.sx - mx, to.sy - my);
    const ux = (to.sx - mx) / back;
    const uy = (to.sy - my) / back;
    const startX = from.sx + (mx - from.sx) / out * (from.r + 2);
    const startY = from.sy + (my - from.sy) / out * (from.r + 2);
    const tipX = to.sx - ux * (to.r + 4);
    const tipY = to.sy - uy * (to.r + 4);
    context.moveTo(startX, startY);
    context.quadraticCurveTo(mx, my, tipX - ux * 6, tipY - uy * 6);
    if (active) {
      // A wide faint pass under the line reads as light without canvas blur.
      context.globalAlpha = line.alpha * .22;
      context.lineWidth = 7;
      context.stroke();
      context.globalAlpha = line.alpha;
      context.lineWidth = 2;
    }
    context.stroke();
    const size = active ? 10 : 8;
    context.beginPath();
    context.moveTo(tipX, tipY);
    context.lineTo(tipX - ux * size - uy * size * .42, tipY - uy * size + ux * size * .42);
    context.lineTo(tipX - ux * size + uy * size * .42, tipY - uy * size - ux * size * .42);
    context.fill();
    line.path = [startX, startY, mx, my, tipX, tipY];
  }

  // Dots travel from caller to callee. Crowded views only animate the selection.
  function drawFlow(now) {
    const crowded = scene.lines.length > 300;
    context.fillStyle = '#ffffff';
    for (const line of scene.lines) {
      if (!line.path || (crowded && !line.active)) continue;
      const [x0, y0, x1, y1, x2, y2] = line.path;
      const count = line.active ? 2 : 1;
      for (let i = 0; i < count; i++) {
        const t = (now * .00016 + line.phase + i / count) % 1;
        const u = 1 - t;
        const x = u * u * x0 + 2 * u * t * x1 + t * t * x2;
        const y = u * u * y0 + 2 * u * t * y1 + t * t * y2;
        const fade = Math.min(1, t * 6, u * 6) * line.alpha;
        context.globalAlpha = fade * .3;
        context.beginPath();
        context.arc(x, y, 4, 0, TAU);
        context.fill();
        context.globalAlpha = fade;
        context.beginPath();
        context.arc(x, y, 1.6, 0, TAU);
        context.fill();
      }
    }
  }

  function drawNode(p) {
    const dim = selected && p.key !== selected && p.key !== focus && p.key !== hovered && !neighbors.has(p.key);
    const alpha = p.alpha ?? 1;
    const side = p.r / BODY * SPRITE;
    // An opaque body first, so lines behind a faded node do not show through.
    context.globalAlpha = alpha;
    context.translate(p.sx, p.sy);
    outline(context, shapeOf(p), p.r);
    context.fillStyle = COLORS.background;
    context.fill();
    context.globalAlpha = alpha * p.fog * (dim ? .5 : 1);
    context.drawImage(sprite(shapeOf(p), colorOf(p)), -side / 2, -side / 2, side, side);
    context.globalAlpha = alpha;
    if (p.key === focus) {
      context.strokeStyle = COLORS.focus;
      context.lineWidth = 2;
      context.beginPath();
      context.arc(0, 0, p.r + 5, 0, TAU);
      context.stroke();
      context.globalAlpha = alpha * .55;
      context.lineWidth = 1;
      context.beginPath();
      context.arc(0, 0, p.r + 10, 0, TAU);
      context.stroke();
    }
    if ((p.key === selected && p.key !== focus) || p.key === hovered) {
      context.globalAlpha = alpha;
      context.strokeStyle = COLORS.strong;
      context.lineWidth = p.key === selected ? 2 : 1.2;
      outline(context, shapeOf(p), p.r + 5);
      context.stroke();
    }
    context.translate(-p.sx, -p.sy);
  }

  function labelOf(p) {
    const { item } = p.node;
    const text = item.name.length > 38 ? item.name.slice(0, 37) + '…' : item.name;
    return (item.parallel ? text + ' @' + item.version.slice(0, 8) : text) +
      (p.key === hovered && !item.operations ? ' · ' + item.service : '');
  }

  function drawLabels(order) {
    const priority = p => (p.key === focus ? 0 : p.key === selected ? 1 : p.key === hovered ? 2 : neighbors.has(p.key) ? 3 : 4);
    // Keep labels clear of the title, camera and direction marker.
    const placed = compact() ? [[0, 0, width, 30], [width - 56, 0, width, height],
      [0, height - 46, 126, height]] : [];
    context.font = '600 12px ' + FONT;
    context.textBaseline = 'middle';
    for (const p of order.toSorted((a, b) => priority(a) - priority(b) || a.far - b.far)) {
      if (p.sx < 0 || p.sx > width) continue;
      const text = labelOf(p);
      if (!widths.has(text)) widths.set(text, context.measureText(text).width);
      const w = widths.get(text);
      const start = p.key === focus;
      const half = start ? 12 : 10;
      const gap = p.r + (start ? 26 : 16);
      const important = priority(p) < 4;
      const middle = Math.max(12, Math.min(width - w - 12, p.sx - w / 2));
      // Below, above, then beside the node. Important labels settle for covering a node.
      const positions = [[middle, p.sy + gap], [middle, p.sy - gap], [p.sx - gap - w, p.sy], [p.sx + gap, p.sy]];
      if (compact()) {
        for (const dy of [-gap, gap]) {
          positions.push([p.sx - w, p.sy + dy], [p.sx, p.sy + dy]);
          positions.push([p.sx - w - 12, p.sy + dy], [p.sx + 12, p.sy + dy]);
        }
      }
      const boxes = positions
        .map(([x, y]) => [x - 8, y - half, x + w + 8, y + half])
        .filter(box => box[0] >= 0 && box[2] <= width && box[1] >= 0 && box[3] <= height &&
          !placed.some(o => box[0] < o[2] && box[2] > o[0] && box[1] < o[3] && box[3] > o[1]));
      const box = boxes.find(b => !order.some(o => o !== p && o.sx + o.r > b[0] && o.sx - o.r < b[2] &&
        o.sy + o.r > b[1] && o.sy - o.r < b[3])) || (important && boxes[0]);
      if (!box) continue;
      placed.push(box);
      const [x, y] = [box[0] + 8, box[1] + half];
      context.globalAlpha = (important ? 1 : selected ? .65 : Math.max(.6, p.fog)) * (p.alpha ?? 1);
      context.fillStyle = start ? COLORS.focus : '#11161bd0';
      context.beginPath();
      context.roundRect(box[0], box[1], box[2] - box[0], box[3] - box[1], 6);
      context.fill();
      context.fillStyle = start ? '#1d1600' : important ? COLORS.strong : COLORS.label;
      context.fillText(text, x, y + .5);
    }
  }

  // The marker names the call direction, which a turned view no longer shows.
  function drawAxes() {
    const { cy, sy, cp, sp } = angles();
    const [x, y, size] = compact() ? [20, height - 14, 12] : [44, height - 46, 26];
    context.font = '600 11px ' + FONT;
    context.lineWidth = 1.5;
    for (const [dx, dy, color, text] of [[0, cp, '#6f7f9f', ''], [sy, -cy * sp, '#6f7f9f', ''], [cy, sy * sp, '#ffd23f', t('explore.callees')]]) {
      const [ex, ey] = [x + dx * size, y + dy * size * (text ? 1 : -1)];
      context.globalAlpha = text ? .95 : .7;
      context.strokeStyle = context.fillStyle = color;
      context.beginPath();
      context.moveTo(x, y);
      context.lineTo(ex, ey);
      context.stroke();
      context.beginPath();
      context.arc(ex, ey, 2.5, 0, TAU);
      context.fill();
      if (text) context.fillText(text, Math.max(6, dx < -.1 ? ex - 52 : ex + 7), ey);
    }
  }

  function draw(now = clock) {
    const ratio = canvas.width / (width || 1);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.globalAlpha = 1;
    context.clearRect(0, 0, width, height);
    project();
    drawStars();
    for (const line of scene.lines) drawLine(line);
    context.setLineDash([]);
    if (!still.matches) drawFlow(now);
    const order = scene.points.toSorted((a, b) => b.far - a.far);
    for (const p of order) drawNode(p);
    drawLabels(order);
    if (scene.points.length) drawAxes();
    context.globalAlpha = 1;
    onZoom(Math.round(camera.zoom / whole * 100));
  }

  const running = () => width && !still.matches && ((flowing && scene.lines.length) || orbiting);

  // Pausing freezes the dots in place instead of restarting them.
  let clock = 0;
  function tick(now) {
    frame = 0;
    const step = Math.min(50, now - last);
    last = now;
    if (flowing) clock += step;
    if (orbiting && !pointers.size && !still.matches) camera.yaw += step * .00012;
    if (transition) {
      const t = Math.min(1, Math.max(0, now - transition.start) / 420);
      const eased = 1 - (1 - t) ** 4;
      for (const move of transition.moves) {
        for (const axis of ['x', 'y', 'z']) move.p[axis] = move.from[axis] + (move.to[axis] - move.from[axis]) * eased;
        if (move.fresh) move.p.alpha = eased;
      }
      for (const key of ['zoom', 'x', 'y']) {
        camera[key] = transition.camera[key] + (transition.target[key] - transition.camera[key]) * eased;
      }
      if (t === 1) transition = null;
      else repaint();
    }
    draw(clock);
    if (running()) repaint();
  }
  function repaint() {
    if (!frame) frame = requestAnimationFrame(tick);
  }
  // Input takes over from a running transition instead of fighting it.
  function settle() {
    if (!transition) return;
    for (const { p, to } of transition.moves) Object.assign(p, to, { alpha: 1 });
    transition = null;
  }
  function animate(before, change) {
    settle();
    const start = { ...camera };
    change();
    if (still.matches || !width || document.hidden) return repaint();
    transition = {
      start: performance.now(), camera: start, target: { ...camera },
      moves: scene.points.map(p => {
        const to = { x: p.x, y: p.y, z: p.z };
        const from = before?.get(p.key);
        return { p, to, from: from || to, fresh: !!before && !from };
      })
    };
    repaint();
  }

  function pick(event) {
    const box = canvas.getBoundingClientRect();
    const [x, y] = [event.clientX - box.left, event.clientY - box.top];
    let best, bestDistance = Infinity;
    for (const p of scene.points) {
      const distance = Math.hypot(p.sx - x, p.sy - y) - p.r;
      if (distance < 8 && distance < bestDistance) [best, bestDistance] = [p, distance];
    }
    return best;
  }

  function zoomBy(factor, x = 0, y = 0) {
    settle();
    fitted = false;
    const next = Math.min(8, Math.max(.05, camera.zoom * factor));
    const ratio = next / camera.zoom;
    camera.x = x - (x - camera.x) * ratio;
    camera.y = y - (y - camera.y) * ratio;
    camera.zoom = next;
    repaint();
  }

  function mark(key) {
    selected = key;
    neighbors = new Set();
    for (const { from, to } of scene.lines) {
      if (from.key === key) neighbors.add(to.key);
      if (to.key === key) neighbors.add(from.key);
      // The start stands for everything expanded from it.
      if (key === focus && from.node.item.internal) neighbors.add(from.key).add(to.key);
    }
  }

  let moved = false;
  canvas.addEventListener('pointerdown', event => {
    settle();
    pointers.set(event.pointerId, event);
    canvas.setPointerCapture(event.pointerId);
    if (pointers.size === 1) moved = false;
  });
  canvas.addEventListener('pointermove', event => {
    const previous = pointers.get(event.pointerId);
    if (!previous) {
      const key = pick(event)?.key;
      if (key !== hovered) {
        hovered = key;
        canvas.style.cursor = key ? 'pointer' : '';
        repaint();
      }
      return;
    }
    const dx = event.clientX - previous.clientX;
    const dy = event.clientY - previous.clientY;
    if (!moved && pointers.size === 1 && Math.hypot(dx, dy) < 4) return;
    moved = true;
    if (pointers.size === 2) {
      const other = [...pointers.values()].find(p => p.pointerId !== event.pointerId);
      const gap = p => Math.hypot(p.clientX - other.clientX, p.clientY - other.clientY) || 1;
      zoomBy(gap(event) / gap(previous));
    } else if (event.shiftKey || event.buttons & 2) {
      fitted = false;
      camera.x += dx;
      camera.y += dy;
    } else {
      fitted = false;
      camera.yaw += dx * .006;
      camera.pitch = Math.min(1.45, Math.max(-1.45, camera.pitch - dy * .006));
    }
    pointers.set(event.pointerId, event);
    repaint();
  });
  const release = event => {
    pointers.delete(event.pointerId);
    if (event.type === 'pointercancel') moved = true;
  };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);
  canvas.addEventListener('pointerleave', () => {
    if (!hovered) return;
    hovered = undefined;
    repaint();
  });
  canvas.addEventListener('contextmenu', event => event.preventDefault());
  canvas.addEventListener('click', event => {
    const p = !moved && pick(event);
    if (p) onSelect(p.node.item);
  });
  canvas.addEventListener('dblclick', event => {
    const p = !moved && pick(event);
    if (p) onOpen(p.node.item);
  });
  canvas.addEventListener('wheel', event => {
    event.preventDefault();
    const box = canvas.getBoundingClientRect();
    const pixels = event.deltaY * (event.deltaMode ? 16 : 1);
    zoomBy(Math.exp(-pixels * .0018), event.clientX - box.left - width / 2, event.clientY - box.top - height / 2);
  }, { passive: false });

  new ResizeObserver(([entry]) => {
    const { width: w, height: h } = entry.contentRect;
    if (!w || !h) {
      // The list took over. Stop animating until the canvas is back.
      width = height = 0;
      return;
    }
    if (w === width && h === height && canvas.width === Math.round(w * devicePixelRatio)) return;
    [width, height] = [w, h];
    canvas.width = Math.round(w * devicePixelRatio);
    canvas.height = Math.round(h * devicePixelRatio);
    settle();
    if (fitted) fit();
    // Assigning a size erased the canvas, so repaint before it is shown.
    cancelAnimationFrame(frame);
    frame = 0;
    draw();
    repaint();
  }).observe(canvas);
  addEventListener('dogstack:locale', repaint);

  return {
    show(view, options) {
      settle();
      const before = new Map(scene.points.map(p => [p.key, { x: p.x, y: p.y, z: p.z }]));
      animate(before, () => {
        focus = options.focus;
        colors = options.colors;
        hovered = undefined;
        scene = layout(view, focus);
        depth = 700 + 2 * Math.max(0, ...scene.points.map(p => Math.hypot(p.x, p.y, p.z)));
        fit();
      });
    },
    select(key) {
      mark(key);
      repaint();
    },
    zoom: factor => zoomBy(factor),
    flow(on) {
      flowing = on;
      repaint();
    },
    orbit(on) {
      orbiting = on;
      repaint();
    },
    reset() {
      animate(null, () => {
        camera = { ...camera, ...VIEW };
        fit();
      });
    },
    center(key) {
      const p = scene.points.find(point => point.key === key);
      if (!p) return;
      animate(null, () => {
        fitted = false;
        camera.zoom = Math.max(1.4, camera.zoom);
        project();
        camera.x = -p.rawX * camera.zoom;
        camera.y = -p.rawY * camera.zoom;
      });
    }
  };
}
