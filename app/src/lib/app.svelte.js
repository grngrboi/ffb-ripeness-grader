// Shared app state: one Grading pipeline, one Inspection store, reactive
// settings and status. Screens import `app` and read/write its fields.

import { createGrader } from './grading/grader.js';
import { createOnnxRuntime } from './grading/onnx-runtime.js';
import { createInspectionStore, DEFAULT_SETTINGS, requestPersistence } from './inspections/store.js';

const MODEL_URL = `${import.meta.env.BASE_URL}model/`;

export const grader = createGrader(createOnnxRuntime());
export const store = createInspectionStore();

export const app = $state({
  view: 'grade',
  settings: { ...DEFAULT_SETTINGS },
  online: navigator.onLine,
  model: { status: 'loading', info: null, error: '' },
  historyVersion: 0, // bump after saving/deleting so History reloads
  toast: '',
});

export const thresholds = () => ({ high: app.settings.thHigh / 100, medium: app.settings.thMed / 100 });

let toastTimer;
export function toast(msg, ms = 2600) {
  app.toast = msg;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { app.toast = ''; }, ms);
}

export async function saveSettings(next) {
  app.settings = { ...app.settings, ...next };
  await store.settings.set($state.snapshot(app.settings));
}

async function loadBundledModel() {
  let json = null;
  try {
    const r = await fetch(`${MODEL_URL}model.json`);
    if (r.ok) json = await r.json();
  } catch { /* optional */ }
  const r = await fetch(`${MODEL_URL}model.onnx`);
  if (!r.ok) throw new Error('model/model.onnx not found');
  return grader.load(await r.arrayBuffer(), json, 'bundled (model/model.onnx)');
}

export async function initModel() {
  app.model = { status: 'loading', info: null, error: '' };
  try {
    const user = await store.userModel.get();
    if (user?.bytes) {
      try { await grader.load(user.bytes, null, `loaded file: ${user.name}`); }
      catch (e) { console.warn('Saved model failed, using bundled', e); await store.userModel.clear(); await loadBundledModel(); }
    } else {
      await loadBundledModel();
    }
    app.model = { status: 'ready', info: { ...grader.info }, error: '' };
  } catch (e) {
    console.error(e);
    app.model = { status: 'error', info: null, error: e.message };
  }
}

export async function useModelFile(file) {
  app.model = { ...app.model, status: 'loading' };
  try {
    const bytes = await file.arrayBuffer();
    await grader.load(bytes, null, `loaded file: ${file.name}`);
    await store.userModel.set(file.name, bytes);
    app.model = { status: 'ready', info: { ...grader.info }, error: '' };
    toast(`Using ${file.name}`);
  } catch (e) {
    toast(`Could not load model: ${e.message}`, 5000);
    await initModel();
  }
}

export async function useBundledModel() {
  await store.userModel.clear();
  await initModel();
  toast('Using the bundled model');
}

export async function boot() {
  addEventListener('online', () => { app.online = true; });
  addEventListener('offline', () => { app.online = false; });
  app.settings = await store.settings.get();
  requestPersistence();
  await initModel();
}
