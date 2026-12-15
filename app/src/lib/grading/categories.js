// Ripeness categories as shown to users (CONTEXT.md vocabulary), in ripening order.
// Model class names are matched loosely, so "Over-ripe", "overripe",
// "terlalu_masak" etc. all map to the same category.

export const CATEGORIES = [
  { key: 'unripe',    label: 'Unripe',     malay: 'Belum masak',   match: /^(unripe|belum[\s_-]*masak|mentah)$/ },
  { key: 'underripe', label: 'Under-ripe', malay: 'Kurang masak',  match: /^(under[\s_-]*ripe|kurang[\s_-]*masak)$/ },
  { key: 'ripe',      label: 'Ripe',       malay: 'Masak',         match: /^(ripe|masak)$/ },
  { key: 'overripe',  label: 'Over-ripe',  malay: 'Terlalu masak', match: /^(over[\s_-]*ripe|terlalu[\s_-]*masak)$/ },
];

export const UNCERTAIN = { key: 'uncertain', label: 'Uncertain', malay: 'Tidak pasti' };

/** @returns {{key:string,label:string,malay:string}} */
export function categoryFor(className) {
  const n = String(className).trim().toLowerCase();
  const c = CATEGORIES.find(c => c.match.test(n));
  return c ? { key: c.key, label: c.label, malay: c.malay } : { key: n, label: String(className), malay: '' };
}

/** Index in ripening order; unknown classes sort last. */
export function ripeningRank(key) {
  const i = CATEGORIES.findIndex(c => c.key === key);
  return i < 0 ? 99 : i;
}
