// Inspection store: everything the app keeps on the phone, in IndexedDB.
//
// Saved inspections (with a thumbnail and a sync status reserved for
// Iteration 3), app settings, and an optional model file loaded by the user.
// Screens never touch IndexedDB directly.

import { openDB } from 'idb';
import { categoryFor } from '../grading/categories.js';

export const DEFAULT_SETTINGS = {
  thHigh: 80,        // % : high confidence from
  thMed: 60,         // % : medium confidence from
  steadyMs: 1200,    // hold-still time before auto-capture
  motionTh: 10,      // motion tolerance (mean grey-level change)
  showRaw: true,     // show % beside each grade
  auto: true,        // auto-capture when steady
};

const newId = () => globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;

/**
 * @param {string} [dbName]
 */
export function createInspectionStore(dbName = 'ffb-grader') {
  const db = openDB(dbName, 2, {
    upgrade(d) {
      if (!d.objectStoreNames.contains('grades')) d.createObjectStore('grades', { keyPath: 'id' }).createIndex('time', 'time');
      if (!d.objectStoreNames.contains('kv')) d.createObjectStore('kv');
    },
  });

  return {
    /**
     * Save a graded bunch.
     * @param {import('../grading/grader.js').GradeResult} result
     * @param {{thumb?:string, origin?:string, model?:string, time?:number}} extra
     */
    async save(result, extra = {}) {
      const rec = {
        id: newId(),
        time: extra.time ?? Date.now(),
        grade: result.className,
        category: result.category.key,
        probs: Object.fromEntries(Object.entries(result.probs).map(([k, v]) => [k, +v.toFixed(5)])),
        topProb: +result.probability.toFixed(5),
        level: result.level,
        uncertain: result.uncertain,
        model: extra.model ?? '',
        ms: Math.round(result.ms),
        origin: extra.origin ?? 'camera',
        thumb: extra.thumb ?? '',
        synced: false, // set when the server acknowledges it (Iteration 3)
      };
      await (await db).put('grades', rec);
      return rec;
    },

    /** Newest first. @param {{since?:number}} [opts] */
    async list({ since = 0 } = {}) {
      const all = await (await db).getAll('grades');
      return all.filter(r => r.time >= since).sort((a, b) => b.time - a.time);
    },

    async remove(id) { await (await db).delete('grades', id); },
    async clear() { await (await db).clear('grades'); },

    /** Inspections not yet acknowledged by the server. */
    async pendingSync() { return (await this.list()).filter(r => !r.synced); },

    /** Count per category key, with uncertain counted on its own. */
    tally(list) {
      const out = { unripe: 0, underripe: 0, ripe: 0, overripe: 0, uncertain: 0 };
      for (const r of list) {
        const k = r.uncertain ? 'uncertain' : (r.category || categoryFor(r.grade).key);
        out[k] = (out[k] || 0) + 1;
      }
      return out;
    },

    /** CSV text, one row per inspection, one p_<class> column per class. */
    toCsv(list) {
      const classes = [...new Set(list.flatMap(r => Object.keys(r.probs)))];
      const head = ['id', 'time_iso', 'grade', 'confidence_level', 'top_prob', 'uncertain',
        ...classes.map(c => `p_${c}`), 'model', 'inference_ms', 'origin', 'synced'];
      const q = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
      return [head.map(q).join(',')].concat(list.map(r => [
        r.id, new Date(r.time).toISOString(), r.grade, r.level, r.topProb, r.uncertain,
        ...classes.map(c => r.probs[c] ?? ''), r.model, r.ms, r.origin, r.synced,
      ].map(q).join(','))).join('\r\n');
    },

    settings: {
      async get() { return { ...DEFAULT_SETTINGS, ...((await (await db).get('kv', 'settings')) || {}) }; },
      async set(s) { await (await db).put('kv', { ...s }, 'settings'); },
    },

    userModel: {
      /** @returns {Promise<{name:string, bytes:ArrayBuffer}|undefined>} */
      async get() { return (await db).get('kv', 'userModel'); },
      async set(name, bytes) { await (await db).put('kv', { name, bytes }, 'userModel'); },
      async clear() { await (await db).delete('kv', 'userModel'); },
    },
  };
}

export async function requestPersistence() {
  try { if (navigator.storage?.persist) return await navigator.storage.persist(); } catch { /* optional */ }
  return false;
}
