// Grading pipeline: photo in, grade out.
//
// Hides the model runtime, category matching, confidence thresholds and the
// "uncertain after two low-confidence retakes" rule (CONTEXT.md, Ch3 3.6.5)
// behind three calls: load(), grade(), newBunch().
//
// The runtime is an adapter: ONNX Runtime Web in the app, a fake in tests.

import { categoryFor, ripeningRank, UNCERTAIN } from './categories.js';

/** Retakes allowed after the first low-confidence attempt before the grade is "uncertain". */
export const MAX_RETAKES = 2;

/** Softmax only if the model didn't already output probabilities. */
export function toProbabilities(out) {
  const sum = out.reduce((a, b) => a + b, 0);
  if (out.every(p => p >= 0) && Math.abs(sum - 1) <= 1e-3) return out;
  const m = Math.max(...out);
  const e = out.map(v => Math.exp(v - m));
  const z = e.reduce((a, b) => a + b, 0);
  return e.map(v => v / z);
}

/** @param {number} p @param {{high:number, medium:number}} th fractions 0..1 */
export function confidenceLevel(p, th) {
  if (p >= th.high) return 'high';
  if (p >= th.medium) return 'medium';
  return 'low';
}

/**
 * @typedef {object} GradeResult
 * @property {string} className     model class name of the top grade
 * @property {{key:string,label:string,malay:string}} category  shown grade (UNCERTAIN when uncertain)
 * @property {{key:string,label:string,malay:string}} likely    top category even when uncertain
 * @property {number} probability   top probability, 0..1
 * @property {'high'|'medium'|'low'} level
 * @property {boolean} uncertain
 * @property {number} lowAttempts   low-confidence attempts so far for this bunch
 * @property {Array<{className:string, category:object, p:number, top:boolean}>} rows  ripening order
 * @property {Record<string, number>} probs  class name -> probability
 * @property {number} ms
 */

/**
 * @param {{ info: object|null, load: Function, classify: Function }} runtime
 */
export function createGrader(runtime) {
  let lowAttempts = 0;

  return {
    get ready() { return !!runtime.info; },
    get info() { return runtime.info; },

    load: (bytes, json, source) => runtime.load(bytes, json, source),

    /** Start a new bunch: forget earlier low-confidence attempts. */
    newBunch() { lowAttempts = 0; },

    /**
     * @param {CanvasImageSource} image @param {number} width @param {number} height
     * @param {{high:number, medium:number}} thresholds fractions 0..1
     * @returns {Promise<GradeResult>}
     */
    async grade(image, width, height, thresholds) {
      if (!runtime.info) throw new Error('Model not loaded');
      const t0 = performance.now();
      const probs = toProbabilities(await runtime.classify(image, width, height));
      const ms = performance.now() - t0;
      const names = runtime.info.names;
      const top = probs.indexOf(Math.max(...probs));
      const level = confidenceLevel(probs[top], thresholds);
      lowAttempts = level === 'low' ? lowAttempts + 1 : 0;
      const uncertain = level === 'low' && lowAttempts > MAX_RETAKES;
      const likely = categoryFor(names[top]);

      const rows = names
        .map((className, i) => ({ className, category: categoryFor(className), p: probs[i], top: i === top }))
        .sort((a, b) => ripeningRank(a.category.key) - ripeningRank(b.category.key));

      return {
        className: names[top],
        category: uncertain ? UNCERTAIN : likely,
        likely,
        probability: probs[top],
        level,
        uncertain,
        lowAttempts,
        rows,
        probs: Object.fromEntries(names.map((n, i) => [n, probs[i]])),
        ms,
      };
    },
  };
}
