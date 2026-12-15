import { describe, it, expect, beforeEach } from 'vitest';
import { createGrader, MAX_RETAKES, toProbabilities } from '../src/lib/grading/grader.js';

const TH = { high: 0.8, medium: 0.6 };
const NAMES = ['Over-ripe', 'Ripe', 'Under-ripe', 'Unripe']; // Ultralytics alphabetical order

/** Fake runtime adapter: returns queued outputs. */
function fakeRuntime(outputs) {
  const queue = [...outputs];
  return {
    info: { names: NAMES },
    load: async () => {},
    classify: async () => queue.shift(),
  };
}

describe('Grading pipeline', () => {
  it('returns the top grade with its Malay label and confidence level', async () => {
    const g = createGrader(fakeRuntime([[0.03, 0.9, 0.05, 0.02]]));
    const r = await g.grade(null, 1, 1, TH);
    expect(r.category).toMatchObject({ key: 'ripe', label: 'Ripe', malay: 'Masak' });
    expect(r.level).toBe('high');
    expect(r.uncertain).toBe(false);
  });

  it('orders the per-grade rows from unripe to over-ripe', async () => {
    const g = createGrader(fakeRuntime([[0.1, 0.2, 0.3, 0.4]]));
    const r = await g.grade(null, 1, 1, TH);
    expect(r.rows.map(x => x.category.key)).toEqual(['unripe', 'underripe', 'ripe', 'overripe']);
    expect(r.rows.find(x => x.top).className).toBe('Unripe');
  });

  it('maps thresholds to high / medium / low', async () => {
    const g = createGrader(fakeRuntime([[0, 0.8, 0.2, 0], [0, 0.7, 0.3, 0], [0.2, 0.5, 0.3, 0]]));
    expect((await g.grade(null, 1, 1, TH)).level).toBe('high');
    expect((await g.grade(null, 1, 1, TH)).level).toBe('medium');
    expect((await g.grade(null, 1, 1, TH)).level).toBe('low');
  });

  describe('uncertain rule', () => {
    const low = [0.3, 0.4, 0.2, 0.1];
    let g;
    beforeEach(() => { g = createGrader(fakeRuntime(Array(10).fill(low))); });

    it(`marks the bunch uncertain only after ${MAX_RETAKES} low-confidence retakes`, async () => {
      const seen = [];
      for (let i = 0; i < MAX_RETAKES + 1; i++) seen.push((await g.grade(null, 1, 1, TH)).uncertain);
      expect(seen).toEqual([false, false, true]);
    });

    it('keeps the likely grade when uncertain', async () => {
      let r;
      for (let i = 0; i < MAX_RETAKES + 1; i++) r = await g.grade(null, 1, 1, TH);
      expect(r.category.key).toBe('uncertain');
      expect(r.likely.key).toBe('ripe');
    });

    it('starts counting again for a new bunch', async () => {
      await g.grade(null, 1, 1, TH);
      await g.grade(null, 1, 1, TH);
      g.newBunch();
      expect((await g.grade(null, 1, 1, TH)).uncertain).toBe(false);
    });
  });

  it('applies softmax to raw logits but leaves probabilities alone', () => {
    const p = toProbabilities([2, 1, 0, -1]);
    expect(p.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 6);
    expect(toProbabilities([0.1, 0.2, 0.3, 0.4])).toEqual([0.1, 0.2, 0.3, 0.4]);
  });

  it('refuses to grade before a model is loaded', async () => {
    const g = createGrader({ info: null, load: async () => {}, classify: async () => [] });
    await expect(g.grade(null, 1, 1, TH)).rejects.toThrow('Model not loaded');
  });
});
