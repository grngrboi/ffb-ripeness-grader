// ONNX Runtime Web adapter for the Grading pipeline.
// Same preprocessing as Ultralytics classify_transforms at inference:
// centred square of the source, scaled to imgsz, RGB, /255, NCHW.

import * as ort from 'onnxruntime-web/wasm';
import { readOnnxMetadata, parseNames, parseImgsz } from './onnx-metadata.js';

const DEFAULT_NAMES = ['Over-ripe', 'Ripe', 'Under-ripe', 'Unripe'];

// Multi-threading needs cross-origin isolation (COOP/COEP), which most static
// hosts don't send. One thread is fast enough for a nano model.
ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;

export function createOnnxRuntime() {
  let session = null;
  let info = null;
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d', { willReadFrequently: true });

  function toTensor(src, sw, sh) {
    const s = info.imgsz;
    const side = Math.min(sw, sh);
    canvas.width = s; canvas.height = s;
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(src, (sw - side) / 2, (sh - side) / 2, side, side, 0, 0, s, s);
    const { data } = ctx.getImageData(0, 0, s, s);
    const plane = s * s, f = new Float32Array(3 * plane);
    for (let i = 0, p = 0; p < plane; i += 4, p++) {
      f[p] = data[i] / 255;
      f[p + plane] = data[i + 1] / 255;
      f[p + 2 * plane] = data[i + 2] / 255;
    }
    return new ort.Tensor('float32', f, [1, 3, s, s]);
  }

  return {
    get info() { return info; },

    /** @param {ArrayBuffer} bytes @param {object|null} json model.json */
    async load(bytes, json = null, source = 'bundled') {
      const meta = readOnnxMetadata(bytes);
      if (meta.task && meta.task !== 'classify') {
        throw new Error(`This ONNX file is a "${meta.task}" model. Export a classification (-cls) model.`);
      }
      const s = await ort.InferenceSession.create(bytes, { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
      const imgsz = json?.imgsz || parseImgsz(meta.imgsz) || 224;
      const next = {
        name: json?.name || meta.description || 'YOLO classifier',
        names: json?.names || parseNames(meta.names) || DEFAULT_NAMES,
        imgsz,
        inputName: s.inputNames[0],
        outputName: s.outputNames[0],
        source,
        exported: json?.exported || meta.date?.slice(0, 10) || '-',
        ultralytics: meta.version || '-',
        sizeMB: (bytes.byteLength / 1e6).toFixed(1),
        runtime: `ONNX Runtime Web ${ort.env.versions?.web || ''} · WASM · ${ort.env.wasm.numThreads} thread(s)`,
      };
      // Warm-up so the first real grade is fast.
      await s.run({ [next.inputName]: new ort.Tensor('float32', new Float32Array(3 * imgsz * imgsz), [1, 3, imgsz, imgsz]) });
      session = s; info = next;
      return info;
    },

    /** @returns {Promise<number[]>} raw model output for one image */
    async classify(src, sw, sh) {
      const out = await session.run({ [info.inputName]: toTensor(src, sw, sh) });
      return Array.from(out[info.outputName].data);
    },
  };
}
