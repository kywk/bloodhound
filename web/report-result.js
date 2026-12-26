// Compare parsed JSON only. Avoid building two full strings for every poll.
// Match the server's field order and distinguish missing keys from null.
function sameValue(a, b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== 'object' || typeof b !== 'object') return false;
  if (Array.isArray(a)) {
    if (!Array.isArray(b) || a.length !== b.length) return false;
    for (let i = 0; i < a.length; i++) {
      if (!sameValue(a[i], b[i])) return false;
    }
    return true;
  }
  if (Array.isArray(b)) return false;
  const keys = Object.keys(a);
  const other = Object.keys(b);
  if (keys.length !== other.length) return false;
  for (let i = 0; i < keys.length; i++) {
    const key = keys[i];
    if (key !== other[i] || !sameValue(a[key], b[key])) return false;
  }
  return true;
}

export function sameResult(previous, next) {
  return sameValue(previous.stats, next.stats) && sameValue(previous.gaps, next.gaps) &&
    sameValue(previous.evidence, next.evidence) && sameValue(previous.paths, next.paths);
}
