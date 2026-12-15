import { Classifier } from './classifier.js';
import { Camera } from './camera.js';
import { categoryFor, orderedRows, confidenceLevel } from './grades.js';
import { grades, kv, requestPersistence } from './store.js';

const $ = id => document.getElementById(id);
const els = {
  video: $('video'), still: $('still'), stage: $('stage'), frame: $('frame'), ring: $('ring'),
  hint: $('hint'), noCam: $('no-camera'), noCamReason: $('no-camera-reason'),
  auto: $('auto-toggle'), capture: $('btn-capture'), flip: $('btn-flip'), file: $('file-input'),
  result: $('result'), resGrade: $('res-grade'), resSub: $('res-grade-sub'), resConf: $('res-conf'),
  resNotice: $('res-notice'), resBars: $('res-bars'), resMeta: $('res-meta'),
  retake: $('btn-retake'), save: $('btn-save'),
  net: $('net-status'), modelStatus: $('model-status'),
  histList: $('history-list'), histSummary: $('history-summary'), histCount: $('history-count'),
  exportBtn: $('btn-export'), clearBtn: $('btn-clear'),
  modelInfo: $('model-info'), modelFile: $('model-file'), modelReset: $('btn-model-reset'),
  thHigh: $('th-high'), thMed: $('th-med'), steadyMs: $('steady-ms'), motionTh: $('motion-th'),
  showRaw: $('show-raw'), settingsSave: $('btn-settings-save'),
  about: $('about-runtime'), update: $('btn-update'), toast: $('toast'),
};

// ---------------- settings ----------------
const DEFAULTS = { thHigh: 80, thMed: 60, steadyMs: 1200, motionTh: 10, showRaw: true, auto: true };
const settings = { ...DEFAULTS, ...JSON.parse(localStorage.getItem('ffb-settings') || '{}') };
const saveSettings = () => localStorage.setItem('ffb-settings', JSON.stringify(settings));
const thresholds = () => ({ high: settings.thHigh / 100, medium: settings.thMed / 100 });

// ---------------- state ----------------
const clf = new Classifier();
let current = null;      // last classification shown in the result panel
let lowStreak = 0;       // low-confidence results in a row for the current bunch
let busy = false;

const camera = new Camera(els.video, {
  onState: s => setHint({
    moving: 'Hold steady…', dark: 'Too dark: find more light',
    bright: 'Too bright: avoid direct glare', holding: 'Hold still… capturing',
  }[s] || 'Fit one bunch inside the square'),
  onProgress: p => {
    els.ring.style.strokeDashoffset = String(289 * (1 - p));
    els.frame.classList.toggle('locked', p >= 1);
  },
  onAutoCapture: () => captureFromCamera(),
});

// ---------------- helpers ----------------
function toast(msg, ms = 2600) {
  els.toast.textContent = msg;
  els.toast.classList.remove('hidden');
  clearTimeout(toast.t);
  toast.t = setTimeout(() => els.toast.classList.add('hidden'), ms);
}
function setHint(t) { els.hint.textContent = t; els.hint.classList.toggle('hidden', !t); }
function setModelStatus(text, kind) {
  els.modelStatus.textContent = text;
  els.modelStatus.className = `pill pill-${kind}`;
}
const pct = p => `${(p * 100).toFixed(1)}%`;
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** Place the dashed square exactly over the centred square the model sees. */
function layoutFrame() {
  const showingStill = !els.still.classList.contains('hidden');
  const w = showingStill ? els.still.width : els.video.videoWidth;
  const h = showingStill ? els.still.height : els.video.videoHeight;
  const sw = els.stage.clientWidth, sh = els.stage.clientHeight;
  if (!w || !h) return;
  const scale = Math.min(sw / w, sh / h); // object-fit: contain
  const side = Math.min(w, h) * scale;
  Object.assign(els.frame.style, { width: `${side}px`, height: `${side}px` });
}
new ResizeObserver(layoutFrame).observe(els.stage);
els.video.addEventListener('loadedmetadata', layoutFrame);

// ---------------- model ----------------
async function loadBundledModel() {
  let json = null;
  try {
    const r = await fetch('model/model.json', { cache: 'no-cache' });
    if (r.ok) json = await r.json();
  } catch { /* optional */ }
  const r = await fetch('model/model.onnx', { cache: 'no-cache' });
  if (!r.ok) throw new Error('model/model.onnx not found');
  return clf.load(await r.arrayBuffer(), json, 'bundled (model/model.onnx)');
}

async function initModel() {
  setModelStatus('Loading model…', 'wait');
  try {
    const user = await kv.get('userModel');
    if (user?.bytes) {
      try {
        await clf.load(user.bytes, null, `loaded file: ${user.name}`);
      } catch (e) {
        console.warn('Saved model failed, falling back to bundled', e);
        await kv.del('userModel');
        await loadBundledModel();
      }
    } else {
      await loadBundledModel();
    }
    setModelStatus(`${clf.info.names.length}-class model ready`, 'ok');
    els.capture.disabled = false;
  } catch (e) {
    console.error(e);
    setModelStatus('No model', 'err');
    setHint('No model yet: add model/model.onnx or load one in Model & settings');
    els.capture.disabled = true;
  }
  renderModelInfo();
}

function renderModelInfo() {
  const i = clf.info;
  const rows = i ? [
    ['Name', i.name], ['Classes', i.names.join(', ')], ['Input size', `${i.imgsz} × ${i.imgsz}`],
    ['File size', `${i.sizeMB} MB`], ['Source', i.source], ['Exported', i.exported],
    ['Ultralytics', i.ultralytics], ['Runtime', `ONNX Runtime Web ${ort.env.versions?.web || ''} · WASM · ${ort.env.wasm.numThreads} thread(s)`],
  ] : [['Status', 'No model loaded']];
  els.modelInfo.innerHTML = rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
}

els.modelFile.addEventListener('change', async () => {
  const f = els.modelFile.files[0];
  els.modelFile.value = '';
  if (!f) return;
  setModelStatus('Loading model…', 'wait');
  try {
    const bytes = await f.arrayBuffer();
    await clf.load(bytes, null, `loaded file: ${f.name}`);
    await kv.set('userModel', { name: f.name, bytes });
    setModelStatus(`${clf.info.names.length}-class model ready`, 'ok');
    els.capture.disabled = false;
    toast(`Using ${f.name}`);
  } catch (e) {
    console.error(e);
    toast(`Could not load model: ${e.message}`, 5000);
    await initModel();
  }
  renderModelInfo();
});

els.modelReset.addEventListener('click', async () => {
  await kv.del('userModel');
  await initModel();
  toast('Using the bundled model');
});

// ---------------- camera ----------------
async function startCamera() {
  try {
    await camera.start();
    els.noCam.classList.add('hidden');
    camera.auto = settings.auto;
    if (clf.ready) setHint(settings.auto ? 'Fit one bunch inside the square' : 'Fit one bunch inside the square, then tap Capture');
    layoutFrame();
  } catch (e) {
    console.warn(e);
    els.noCam.classList.remove('hidden');
    els.noCamReason.textContent = `${e.name === 'NotAllowedError' ? 'Camera permission was denied.' : e.message} Use “Pick photo” to grade an image from this device.`;
    els.frame.classList.add('hidden');
    setHint('');
  }
}

els.flip.addEventListener('click', () => camera.flip().then(layoutFrame).catch(() => toast('Could not switch camera')));
els.auto.checked = settings.auto;
els.auto.addEventListener('change', () => {
  settings.auto = els.auto.checked; saveSettings();
  camera.auto = settings.auto;
  if (!settings.auto) { camera.onProgress(0); setHint('Tap Capture when the bunch fills the square'); }
});

// ---------------- grading ----------------
function showStill(src, w, h) {
  els.still.width = w; els.still.height = h;
  els.still.getContext('2d').drawImage(src, 0, 0, w, h);
  els.still.classList.remove('hidden');
  els.frame.classList.remove('hidden');
  layoutFrame();
}

async function grade(src, w, h, origin) {
  if (busy || !clf.ready) return;
  busy = true;
  camera.disarm();
  try {
    showStill(src, w, h);
    setHint('Grading…');
    const r = await clf.classify(els.still, w, h);
    current = { ...r, origin, time: Date.now() };
    renderResult();
    setHint('');
  } catch (e) {
    console.error(e);
    toast(`Grading failed: ${e.message}`, 5000);
    resetToLive();
  } finally {
    busy = false;
  }
}

function captureFromCamera() {
  if (!camera.running || !camera.width) return;
  grade(els.video, camera.width, camera.height, 'camera');
}

els.capture.addEventListener('click', () => {
  if (!els.result.classList.contains('hidden')) resetToLive(true);
  captureFromCamera();
});

els.file.addEventListener('change', async () => {
  const f = els.file.files[0];
  els.file.value = '';
  if (!f) return;
  try {
    const bmp = await createImageBitmap(f, { imageOrientation: 'from-image' });
    els.frame.classList.remove('hidden');
    await grade(bmp, bmp.width, bmp.height, `file:${f.name}`);
    bmp.close?.();
  } catch (e) {
    toast(`Could not open image: ${e.message}`, 4000);
  }
});

function renderResult() {
  const th = thresholds();
  const p = current.probs[current.top];
  const cat = categoryFor(current.names[current.top]);
  const level = confidenceLevel(p, th);
  if (level === 'low') lowStreak += 1; else lowStreak = 0;
  // CONTEXT.md: an uncertain grade is saved after two low-confidence retakes
  // (first attempt + 2 retakes all low).
  current.level = level;
  current.uncertain = level === 'low' && lowStreak >= 3;

  els.resGrade.textContent = current.uncertain ? `Uncertain: likely ${cat.label}` : cat.label;
  els.resGrade.style.color = cat.color;
  els.resSub.textContent = cat.malay ? `(${cat.malay})` : '';
  els.resConf.textContent = `${level[0].toUpperCase()}${level.slice(1)} confidence`;
  els.resConf.className = `conf-badge ${level}`;

  const n = els.resNotice;
  n.className = 'notice hidden';
  if (current.uncertain) {
    n.textContent = 'Still low confidence after two retakes. Saved grades will be marked uncertain; please decide the grade yourself.';
    n.className = 'notice warn';
  } else if (level === 'low') {
    n.textContent = `Low confidence. Retake from another angle or in better light (retake ${lowStreak} of 2).`;
    n.className = 'notice';
  }

  const rows = orderedRows(current.names, current.probs);
  els.resBars.innerHTML = rows.map(r => `
    <div class="bar ${r.i === current.top ? 'top' : ''}">
      <div class="name">${esc(r.cat.label)}${r.cat.malay ? `<small>${esc(r.cat.malay)}</small>` : ''}</div>
      <div class="track"><div class="fill" style="background:${r.cat.color}" data-w="${(r.p * 100).toFixed(2)}"></div></div>
      <div class="val">${settings.showRaw ? pct(r.p) : ''}</div>
    </div>`).join('');
  requestAnimationFrame(() => els.resBars.querySelectorAll('.fill').forEach(f => { f.style.width = `${f.dataset.w}%`; }));
  els.resMeta.textContent = `${clf.info.name} · ${current.ms.toFixed(0)} ms on this device · ${current.origin === 'camera' ? 'camera' : 'photo'}`;
  els.save.textContent = current.uncertain ? 'Save as uncertain' : 'Save grade';
  els.result.classList.remove('hidden');
  if (window.matchMedia('(max-width: 859px)').matches) els.result.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function resetToLive(keepStreak = false) {
  if (!keepStreak) lowStreak = 0;
  current = null;
  els.result.classList.add('hidden');
  els.still.classList.add('hidden');
  if (camera.running) {
    els.frame.classList.remove('hidden');
    camera.arm();
    setHint(settings.auto ? 'Fit one bunch inside the square' : 'Tap Capture when the bunch fills the square');
  } else {
    els.frame.classList.add('hidden');
  }
  layoutFrame();
}

els.retake.addEventListener('click', () => resetToLive(true));

function thumbnail() {
  const c = document.createElement('canvas');
  const s = 160, side = Math.min(els.still.width, els.still.height);
  c.width = c.height = s;
  c.getContext('2d').drawImage(els.still, (els.still.width - side) / 2, (els.still.height - side) / 2, side, side, 0, 0, s, s);
  return c.toDataURL('image/jpeg', 0.72);
}

els.save.addEventListener('click', async () => {
  if (!current) return;
  const rec = {
    id: (crypto.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`),
    time: current.time,
    grade: current.names[current.top],
    probs: Object.fromEntries(current.names.map((n, i) => [n, +current.probs[i].toFixed(5)])),
    topProb: +current.probs[current.top].toFixed(5),
    level: current.level,
    uncertain: current.uncertain,
    model: clf.info.name,
    ms: Math.round(current.ms),
    origin: current.origin,
    thumb: thumbnail(),
    synced: false, // reserved for syncing to the web app later
  };
  await grades.add(rec);
  toast(rec.uncertain ? 'Saved as uncertain grade' : `Saved: ${categoryFor(rec.grade).label}`);
  resetToLive(false);
  renderHistory();
});

// ---------------- history ----------------
async function renderHistory() {
  const list = await grades.all();
  els.histCount.textContent = list.length ? `(${list.length})` : '';
  if (!list.length) {
    els.histSummary.textContent = 'No grades saved yet.';
    els.histList.innerHTML = '';
    return;
  }
  const counts = {};
  list.forEach(r => { const l = categoryFor(r.grade).label; counts[l] = (counts[l] || 0) + 1; });
  els.histSummary.textContent = `${list.length} saved · ` + Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(' · ');
  els.histList.innerHTML = list.map(r => {
    const c = categoryFor(r.grade);
    const t = new Date(r.time);
    return `<li>
      <img src="${r.thumb}" alt="">
      <div>
        <div class="h-grade" style="color:${c.color}">${esc(c.label)} <span class="h-sub">${esc(c.malay)}</span></div>
        <div class="h-sub">${t.toLocaleDateString()} ${t.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} · ${esc(r.level)} confidence${settings.showRaw ? ` (${pct(r.topProb)})` : ''}</div>
      </div>
      <div class="h-right">
        ${r.uncertain ? '<span class="tag uncertain">Uncertain</span>' : ''}
        <span class="tag">${r.synced ? 'Synced' : 'On device'}</span>
        <button class="del" data-id="${esc(r.id)}" aria-label="Delete">✕</button>
      </div>
    </li>`;
  }).join('');
}

els.histList.addEventListener('click', async e => {
  const b = e.target.closest('.del');
  if (!b) return;
  await grades.remove(b.dataset.id);
  renderHistory();
});

els.clearBtn.addEventListener('click', async () => {
  if (els.clearBtn.dataset.confirm !== '1') {
    els.clearBtn.dataset.confirm = '1';
    els.clearBtn.textContent = 'Tap again to clear all';
    setTimeout(() => { els.clearBtn.dataset.confirm = ''; els.clearBtn.textContent = 'Clear'; }, 3000);
    return;
  }
  els.clearBtn.dataset.confirm = '';
  els.clearBtn.textContent = 'Clear';
  await grades.clear();
  renderHistory();
});

els.exportBtn.addEventListener('click', async () => {
  const list = await grades.all();
  if (!list.length) return toast('Nothing to export');
  const classes = [...new Set(list.flatMap(r => Object.keys(r.probs)))];
  const head = ['id', 'time_iso', 'grade', 'confidence_level', 'top_prob', 'uncertain', ...classes.map(c => `p_${c}`), 'model', 'inference_ms', 'origin'];
  const q = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const lines = [head.map(q).join(',')].concat(list.map(r => [
    r.id, new Date(r.time).toISOString(), r.grade, r.level, r.topProb, r.uncertain,
    ...classes.map(c => r.probs[c] ?? ''), r.model, r.ms, r.origin,
  ].map(q).join(',')));
  const blob = new Blob([lines.join('\r\n')], { type: 'text/csv' });
  const a = Object.assign(document.createElement('a'), {
    href: URL.createObjectURL(blob), download: `ffb-grades-${new Date().toISOString().slice(0, 10)}.csv`,
  });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
});

// ---------------- settings view ----------------
function fillSettings() {
  els.thHigh.value = settings.thHigh; els.thMed.value = settings.thMed;
  els.steadyMs.value = settings.steadyMs; els.motionTh.value = settings.motionTh;
  els.showRaw.checked = settings.showRaw;
  camera.steadyMs = settings.steadyMs; camera.motionTh = settings.motionTh;
}
els.settingsSave.addEventListener('click', () => {
  const hi = +els.thHigh.value, med = +els.thMed.value;
  if (!(hi > med && med >= 0 && hi <= 100)) return toast('“High” must be above “Medium”');
  Object.assign(settings, {
    thHigh: hi, thMed: med,
    steadyMs: Math.max(300, +els.steadyMs.value || DEFAULTS.steadyMs),
    motionTh: Math.max(1, +els.motionTh.value || DEFAULTS.motionTh),
    showRaw: els.showRaw.checked,
  });
  saveSettings(); fillSettings();
  if (current) { lowStreak = Math.max(0, lowStreak - 1); renderResult(); }
  renderHistory();
  toast('Settings saved');
});

// ---------------- tabs ----------------
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => {
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('active', x === t));
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === `view-${t.dataset.view}`));
  if (t.dataset.view === 'grade') {
    if (!camera.running && els.noCam.classList.contains('hidden')) startCamera();
  } else if (t.dataset.view === 'history') {
    renderHistory();
  }
}));

// Release the camera when the app is in the background (battery, privacy).
document.addEventListener('visibilitychange', () => {
  if (document.hidden) camera.stop();
  else if (document.querySelector('.tab.active').dataset.view === 'grade' && els.noCam.classList.contains('hidden')) {
    startCamera().then(() => { if (current) camera.disarm(); });
  }
});

// ---------------- online / offline + service worker ----------------
function updateNet() {
  els.net.textContent = navigator.onLine ? 'Online' : 'Offline';
  els.net.className = `pill ${navigator.onLine ? '' : 'pill-off'}`;
}
addEventListener('online', updateNet);
addEventListener('offline', updateNet);

let swReg = null;
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('sw.js').then(r => { swReg = r; }).catch(e => console.warn('SW failed', e));
  let reloaded = false;
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (reloaded) return; reloaded = true; location.reload();
  });
}
els.update.addEventListener('click', async () => {
  if (!swReg) return toast('Offline support is not active in this browser');
  await swReg.update();
  toast(swReg.installing || swReg.waiting ? 'Updating…' : 'You have the latest version');
});

// ---------------- boot ----------------
(async function boot() {
  updateNet();
  fillSettings();
  requestPersistence();
  els.about.textContent = `Secure context: ${window.isSecureContext ? 'yes' : 'no'} · Camera API: ${Camera.supported() ? 'yes' : 'no'} · Cross-origin isolated: ${self.crossOriginIsolated ? 'yes' : 'no'}`;
  renderHistory();
  await Promise.all([initModel(), startCamera()]);
  if (clf.ready && camera.running) setHint(settings.auto ? 'Fit one bunch inside the square' : 'Tap Capture when the bunch fills the square');
})();
