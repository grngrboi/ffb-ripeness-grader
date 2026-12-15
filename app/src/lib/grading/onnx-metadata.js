// Reads class names and input size from an Ultralytics ONNX export.
// Tiny protobuf reader for ModelProto.metadata_props (field 14).

function readVarint(buf, pos) {
  let result = 0, shift = 0, b;
  do {
    b = buf[pos++];
    result += (b & 0x7f) * 2 ** shift;
    shift += 7;
  } while (b & 0x80);
  return [result, pos];
}

/** @returns {Record<string,string>} the model's metadata_props */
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
      } else break;
    }
  } catch { /* metadata is optional */ }
  return meta;
}

/** Ultralytics writes a Python dict repr: "{0: 'Over-ripe', 1: 'Ripe', ...}" */
export function parseNames(str) {
  if (!str) return null;
  const out = [];
  for (const m of str.matchAll(/(\d+)\s*:\s*(['"])(.*?)\2/g)) out[+m[1]] = m[3];
  return out.length ? out : null;
}

export function parseImgsz(str) {
  if (!str) return null;
  const n = str.match(/\d+/);
  return n ? +n[0] : null;
}
