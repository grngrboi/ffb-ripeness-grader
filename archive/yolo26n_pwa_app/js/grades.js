// Ripeness categories as shown to users (CONTEXT.md vocabulary).
// Model class names are matched loosely, so "Over-ripe", "overripe",
// "terlalu_masak" etc. all map to the same category.

export const CATEGORIES = [
  { key: 'unripe',     label: 'Unripe',     malay: 'Belum masak',   color: 'var(--unripe)',
    match: /^(unripe|belum[\s_-]*masak|mentah)$/ },
  { key: 'underripe',  label: 'Under-ripe', malay: 'Kurang masak',  color: 'var(--underripe)',
    match: /^(under[\s_-]*ripe|kurang[\s_-]*masak)$/ },
  { key: 'ripe',       label: 'Ripe',       malay: 'Masak',         color: 'var(--ripe)',
    match: /^(ripe|masak)$/ },
  { key: 'overripe',   label: 'Over-ripe',  malay: 'Terlalu masak', color: 'var(--overripe)',
    match: /^(over[\s_-]*ripe|terlalu[\s_-]*masak)$/ },
];

export function categoryFor(className) {
  const n = String(className).trim().toLowerCase();
  return CATEGORIES.find(c => c.match.test(n)) ||
    { key: n, label: className, malay: '', color: 'var(--muted)' };
}

/** Rows ordered unripe → over-ripe (ripening order), unknown classes last. */
export function orderedRows(names, probs) {
  const rows = names.map((name, i) => ({ i, name, p: probs[i], cat: categoryFor(name) }));
  const rank = r => { const k = CATEGORIES.findIndex(c => c.key === r.cat.key); return k < 0 ? 99 : k; };
  return rows.sort((a, b) => rank(a) - rank(b));
}

/** Confidence level shown to users instead of a raw percentage. */
export function confidenceLevel(p, th) {
  if (p >= th.high) return 'high';
  if (p >= th.medium) return 'medium';
  return 'low';
}
