import 'fake-indexeddb/auto';
import { describe, it, expect } from 'vitest';
import { createInspectionStore, DEFAULT_SETTINGS } from '../src/lib/inspections/store.js';

let n = 0;
const fresh = () => createInspectionStore(`test-${++n}`);
const result = (key, className, extra = {}) => ({
  className, category: { key }, probability: 0.9, level: 'high', uncertain: false,
  probs: { [className]: 0.9 }, ms: 12.4, ...extra,
});

describe('Inspection store', () => {
  it('saves inspections and lists them newest first, unsynced', async () => {
    const s = fresh();
    await s.save(result('ripe', 'Ripe'), { time: 1 });
    await s.save(result('unripe', 'Unripe'), { time: 2 });
    const list = await s.list();
    expect(list.map(r => r.grade)).toEqual(['Unripe', 'Ripe']);
    expect((await s.pendingSync()).length).toBe(2);
  });

  it('filters by time and tallies by category, uncertain separately', async () => {
    const s = fresh();
    await s.save(result('ripe', 'Ripe'), { time: 100 });
    await s.save(result('ripe', 'Ripe'), { time: 200 });
    await s.save(result('uncertain', 'Ripe', { uncertain: true, level: 'low' }), { time: 300 });
    await s.save(result('overripe', 'Over-ripe'), { time: 50 });
    const today = await s.list({ since: 100 });
    expect(s.tally(today)).toMatchObject({ ripe: 2, uncertain: 1, overripe: 0 });
  });

  it('exports CSV with one probability column per class', async () => {
    const s = fresh();
    await s.save(result('ripe', 'Ripe'), { time: 0 });
    const csv = s.toCsv(await s.list());
    const [head, row] = csv.split('\r\n');
    expect(head).toContain('"p_Ripe"');
    expect(row).toContain('"Ripe"');
  });

  it('removes and clears', async () => {
    const s = fresh();
    const a = await s.save(result('ripe', 'Ripe'));
    await s.save(result('ripe', 'Ripe'));
    await s.remove(a.id);
    expect((await s.list()).length).toBe(1);
    await s.clear();
    expect(await s.list()).toEqual([]);
  });

  it('returns default settings until saved, then the saved values', async () => {
    const s = fresh();
    expect(await s.settings.get()).toEqual(DEFAULT_SETTINGS);
    await s.settings.set({ ...DEFAULT_SETTINGS, thHigh: 85 });
    expect((await s.settings.get()).thHigh).toBe(85);
  });

  it('keeps a user-loaded model until cleared', async () => {
    const s = fresh();
    await s.userModel.set('m.onnx', new ArrayBuffer(4));
    expect((await s.userModel.get()).name).toBe('m.onnx');
    await s.userModel.clear();
    expect(await s.userModel.get()).toBeUndefined();
  });
});
