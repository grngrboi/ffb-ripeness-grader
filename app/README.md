# FFB Ripeness Grader (Svelte PWA)

The redesigned phone app: Svelte 5 + Vite 8 + Tailwind CSS 4 + vite-plugin-pwa 2,
with ONNX Runtime Web 1.31.1 running your YOLO classifier on the device. It works
fully offline after the first visit, like the earlier vanilla-JS prototype, now in
`archive/yolo26n_pwa_app`.

## Run it (Windows, once Node.js 22 LTS or newer is installed)

```bat
cd "C:\Users\Jeremmy\Desktop\UNIMAS\ACADEMIC\Y4S1\FYP\04_Program\app"
npm install
npm run dev        :: live-reload while you edit, http://localhost:5173
npm test           :: unit tests for the Grading pipeline and Inspection store
npm run build      :: builds the installable offline app into dist\
npm run preview    :: serves dist\ on http://localhost:4173 (service worker active)
```

The service worker only runs in `build` + `preview` (or on a real HTTPS host), not
in `dev`. Phones need HTTPS for the camera: see "Open it on a phone" in
`archive\yolo26n_pwa_app\README_original.md` (same steps, point them at `dist\`).

## Plug in your trained model

```bat
cd ..\training
python export_for_pwa.py runs\yolo26n_cls\weights\best.pt
cd ..\app
npm run build
```

`export_for_pwa.py` writes `public\model\model.onnx` and `model.json`. The build
gives every file a new revision, so installed phones show "A new version is
ready" and pick up the new model with one tap. No manual cache version bump.

## Where things live

```
src/
  lib/grading/        Grading pipeline: photo in, grade out
    grader.js           grade(), newBunch(): thresholds + "uncertain after 2 retakes"
    onnx-runtime.js     ONNX Runtime Web adapter (preprocessing + inference)
    onnx-metadata.js    reads class names / input size from the ONNX file
    categories.js       Unripe, Under-ripe, Ripe, Over-ripe (+ Malay labels)
  lib/inspections/
    store.js            Inspection store: save, list, tally, CSV, settings, user model (IndexedDB via idb)
  lib/camera.js         live camera + steadiness auto-capture
  lib/app.svelte.js     shared state (settings, model status, toast)
  screens/              GradeScreen, ResultSheet, HistoryScreen, SettingsScreen
  components/           TabBar, UpdateBanner, Icon
  app.css               Tailwind theme: brand and grade colours
public/                 icons, model/ (copied into dist as-is)
tests/                  vitest: grader.test.js, store.test.js
vite.config.js          PWA manifest + Workbox precache (size limit raised for the 14 MB .wasm)
```

Screens never call ONNX Runtime or IndexedDB directly; they go through the
Grading pipeline and the Inspection store. Tests use a fake runtime adapter, so
the grading rules are checked without a browser or a model.
