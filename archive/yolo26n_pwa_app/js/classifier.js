// On-device YOLO classification with ONNX Runtime Web (global `ort`).
//
// Works with any Ultralytics classification export, e.g.
//   yolo export model=best.pt format=onnx imgsz=224
// Class names and input size come from (in order of priority):
//   1. model/model.json written by training/export_for_pwa.py
//   2. the ONNX file's own Ultralytics metadata ("names", "imgsz")
//   3. DEFAULT_NAMES below (Ultralytics sorts class folders alphabetically)

const DEFAULT_NAMES = ['Over-ripe', 'Ripe', 'Under-ripe', 'Unripe'];

/* global ort */
ort.env.wasm.wasmPaths = new URL('../vendor/ort/', import.meta.url).href;
// Multi-threading needs cross-origin isolation (COOP/COEP headers), which most
// static hosts don't send. Single thread is fast enough for a nano model.
ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;

// ---------- tiny protobuf reader for ONNX ModelProto.metadata_props ----------
function readVarint(buf, pos) {
  let result = 0, shift = 0, b;
  do {
    b = buf[pos++];
    result += (b & 0x7f) * 2 ** shift;
    shift += 7;
  } while (b & 0x80);
  return [result, pos];
}

/** Returns {key: value} of the model's metadata_props (field 14 of ModelProto). */
export function readOnnxMetadata(bytes) {
  const buf = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  const dec = new TextDecoder();
  const meta = {};
  let pos = 0;
  try {
    while (pos < buf.length) {
      let tag; [tag, pos] = readVarint(buf, pos);
      const field = Math.floor(tag / 8), wire = tag & 7;
      if (wire === 0) { [, pos] = readVarint(buf, pos); }
      else if (wire === 1) { pos += 8; }
      else if (wire === 5) { pos += 4; }
      else if (wire === 2) {
        let len; [len, pos] = readVarint(buf, pos);
        if (field === 14) {
          // StringStringEntryProto { key = 1; value = 2; }
          const end = pos + len; let p = pos, k = '', v = '';
          while (p < end) {
            let t; [t, p] = readVarint(buf, p);
            let l; [l, p] = readVarint(buf, p);
            const s = dec.decode(buf.subarray(p, p + l)); p += l;
            if ((t >> 3) === 1) k = s; else if ((t >> 3) === 2) v = s;
          }
          meta[k] = v;
        }
        pos += len;
      } else break; // unknown wire type: stop quietly
    }
  } catch { /* metadata is optional */ }
  return meta;
}

function parseNames(str) {
  // Ultralytics writes a Python dict repr: "{0: 'Over-ripe', 1: 'Ripe', ...}"
  if (!str) return null;
  const out = [];
  for (const m of str.matchAll(/(\d+)\s*:\s*(['"])(.*?)\2/g)) out[+m[1]] = m[3];
  return out.length ? out : null;
}

function parseImgsz(str) {
  if (!str) return null;
  const n = str.match(/\d+/);
  return n ? +n[0] : null;
}

// ---------------------------------------------------------------------------
export class Classifier {
  constructor() {
    this.session = null;
    this.info = null;
    this.canvas = document.createElement('canvas');
    this.ctx = this.canvas.getContext('2d', { willReadFrequently: true });
  }

  get ready() { return !!this.session; }

  /** @param {ArrayBuffer} onnxBytes @param {object|null} json from model.json */
  async load(onnxBytes, json = null, sourceLabel = 'bundled') {
    const meta = readOnnxMetadata(onnxBytes);
    const session = await ort.InferenceSession.create(onnxBytes, {
      executionProviders: ['wasm'],
      graphOptimizationLevel: 'all',
    });
    const inputName = session.inputNames[0];
    const outputName = session.outputNames[0];
    const names = json?.names || parseNames(meta.names) || DEFAULT_NAMES;
    const imgsz = json?.imgsz || parseImgsz(meta.imgsz) || 224;
    if (meta.task && meta.task !== 'classify') {
      throw new Error(`This ONNX file is a "${meta.task}" model. Export a classification (-cls) model.`);
    }
    this.session = session;
    this.info = {
      name: json?.name || meta.description || 'YOLO classifier',
      names, imgsz, inputName, outputName,
      source: sourceLabel,
      exported: json?.exported || meta.date?.slice(0, 10) || '—',
      ultralytics: meta.version || '—',
      sizeMB: (onnxBytes.byteLength / 1e6).toFixed(1),
    };
    // Warm-up so the first real grade is fast.
    await this.session.run({ [inputName]: new ort.Tensor('float32', new Float32Array(3 * imgsz * imgsz), [1, 3, imgsz, imgsz]) });
    return this.info;
  }

  /**
   * Same preprocessing as Ultralytics classify_transforms at inference:
   * resize short side to imgsz, center crop imgsz x imgsz, RGB, /255, CHW.
   * (Equivalent to: take the centred square of the source, scale to imgsz.)
   * @param {CanvasImageSource} src  @param {number} sw  @param {number} sh
   */
  toTensor(src, sw, sh) {
    const s = this.info.imgsz;
    const side = Math.min(sw, sh);
    const sx = (sw - side) / 2, sy = (sh - side) / 2;
    this.canvas.width = s; this.canvas.height = s;
    this.ctx.imageSmoothingEnabled = true;
    this.ctx.imageSmoothingQuality = 'high';
    this.ctx.drawImage(src, sx, sy, side, side, 0, 0, s, s);
    const { data } = this.ctx.getImageData(0, 0, s, s);
    const plane = s * s, f = new Float32Array(3 * plane);
    for (let i = 0, p = 0; p < plane; i += 4, p++) {
      f[p] = data[i] / 255;
      f[p + plane] = data[i + 1] / 255;
      f[p + 2 * plane] = data[i + 2] / 255;
    }
    return new ort.Tensor('float32', f, [1, 3, s, s]);
  }

  /** @returns {{probs:number[], names:string[], top:number, ms:number}} */
  async classify(src, sw, sh) {
    if (!this.session) throw new Error('Model not loaded');
    const t0 = performance.now();
    const input = this.toTensor(src, sw, sh);
    const out = await this.session.run({ [this.info.inputName]: input });
    let probs = Array.from(out[this.info.outputName].data);
    // Ultralytics exports already apply softmax; guard in case a model doesn't.
    const sum = probs.reduce((a, b) => a + b, 0);
    if (probs.some(p => p < 0) || Math.abs(sum - 1) > 1e-3) {
      const m = Math.max(...probs), e = probs.map(p => Math.exp(p - m)), z = e.reduce((a, b) => a + b, 0);
      probs = e.map(v => v / z);
    }
    const top = probs.indexOf(Math.max(...probs));
    return { probs, names: this.info.names, top, ms: performance.now() - t0 };
  }
}
