<script>
  import { onMount } from 'svelte';
  import { Camera } from '../lib/camera.js';
  import { app, grader, store, thresholds, toast, saveSettings } from '../lib/app.svelte.js';
  import Icon from '../components/Icon.svelte';
  import ResultSheet from './ResultSheet.svelte';

  let video = $state();
  let still = $state();
  let fileInput = $state();

  let cameraOk = $state(true);
  let cameraError = $state('');
  let hint = $state('Starting camera…');
  let progress = $state(0);
  let showingStill = $state(false);
  let busy = $state(false);
  let result = $state(null);
  let origin = 'camera';

  const RING = 2 * Math.PI * 46;
  const hints = {
    moving: ['Hold steady…', 'Tahan stabil…'],
    dark: ['Too dark: find more light', 'Terlalu gelap'],
    bright: ['Too bright: avoid glare', 'Terlalu terang'],
    holding: ['Hold still… capturing', 'Tahan… mengambil gambar'],
  };
  const idleHint = () => app.settings.auto ? 'Fit one bunch inside the frame' : 'Fit one bunch, then tap the shutter';

  let camera;

  async function startCamera() {
    try {
      await camera.start();
      cameraOk = true;
      camera.auto = app.settings.auto;
      camera.steadyMs = app.settings.steadyMs;
      camera.motionTh = app.settings.motionTh;
      if (result) camera.disarm();
      hint = idleHint();
    } catch (e) {
      cameraOk = false;
      cameraError = e.name === 'NotAllowedError' ? 'Camera permission was denied.' : e.message;
      hint = '';
    }
  }

  onMount(() => {
    camera = new Camera(video, {
      onState: s => { hint = (hints[s] || [idleHint()]).join(' · '); },
      onProgress: p => { progress = p; },
      onAutoCapture: () => captureFromCamera(),
    });
    startCamera();
    const onVis = () => (document.hidden ? camera.stop() : startCamera());
    document.addEventListener('visibilitychange', onVis);
    return () => { document.removeEventListener('visibilitychange', onVis); camera.stop(); };
  });

  // Keep the camera in step with settings changed elsewhere.
  $effect(() => {
    if (!camera) return;
    camera.auto = app.settings.auto;
    camera.steadyMs = app.settings.steadyMs;
    camera.motionTh = app.settings.motionTh;
  });

  async function grade(src, w, h, from) {
    if (busy || !grader.ready) return;
    busy = true;
    origin = from;
    camera.disarm();
    try {
      still.width = w; still.height = h;
      still.getContext('2d').drawImage(src, 0, 0, w, h);
      showingStill = true;
      hint = 'Grading… · Menggred…';
      result = await grader.grade(still, w, h, thresholds());
      hint = '';
    } catch (e) {
      console.error(e);
      toast(`Grading failed: ${e.message}`, 5000);
      backToLive();
    } finally {
      busy = false;
    }
  }

  function captureFromCamera() {
    if (!camera?.running || !camera.width) return;
    grade(video, camera.width, camera.height, 'camera');
  }

  function shutter() {
    if (result) backToLive();
    captureFromCamera();
  }

  async function pickPhoto() {
    const f = fileInput.files[0];
    fileInput.value = '';
    if (!f) return;
    try {
      const bmp = await createImageBitmap(f, { imageOrientation: 'from-image' });
      await grade(bmp, bmp.width, bmp.height, `file:${f.name}`);
      bmp.close?.();
    } catch (e) {
      toast(`Could not open image: ${e.message}`, 4000);
    }
  }

  function backToLive() {
    result = null;
    showingStill = false;
    progress = 0;
    hint = cameraOk ? idleHint() : '';
    camera?.arm();
  }

  /** Retake the same bunch: low-confidence attempts keep counting. */
  function retake() { backToLive(); }

  /** Start over with another bunch. */
  function discard() { grader.newBunch(); backToLive(); }

  function thumbnail() {
    const c = document.createElement('canvas');
    const s = 160, side = Math.min(still.width, still.height);
    c.width = c.height = s;
    c.getContext('2d').drawImage(still, (still.width - side) / 2, (still.height - side) / 2, side, side, 0, 0, s, s);
    return c.toDataURL('image/jpeg', 0.72);
  }

  async function save() {
    const rec = await store.save(result, { thumb: thumbnail(), origin, model: grader.info.name });
    toast(rec.uncertain ? 'Saved as uncertain · Disimpan sebagai tidak pasti' : `Saved: ${result.category.label} · Disimpan`);
    app.historyVersion++;
    grader.newBunch();
    backToLive();
  }

  const toggleAuto = () => saveSettings({ auto: !app.settings.auto });
</script>

<div class="flex h-full flex-col">
  <!-- Square viewfinder: exactly the centred square the model sees. -->
  <div class="px-3">
    <div class="relative aspect-square w-full overflow-hidden rounded-3xl bg-brand-900 shadow-inner">
      <!-- svelte-ignore a11y_media_has_caption -->
      <video bind:this={video} class="absolute inset-0 h-full w-full object-cover {showingStill ? 'invisible' : ''}" playsinline muted autoplay></video>
      <canvas bind:this={still} class="absolute inset-0 h-full w-full object-cover {showingStill ? '' : 'hidden'}"></canvas>

      {#if cameraOk && !showingStill}
        <svg class="pointer-events-none absolute inset-0 m-auto h-3/4 w-3/4" viewBox="0 0 100 100" aria-hidden="true">
          <circle cx="50" cy="50" r="46" fill="none" stroke="rgba(255,255,255,.35)" stroke-width="1.5" stroke-dasharray="3 3" />
          <circle cx="50" cy="50" r="46" fill="none" stroke="var(--color-amber)" stroke-width="3" stroke-linecap="round"
            stroke-dasharray={RING} stroke-dashoffset={RING * (1 - progress)} transform="rotate(-90 50 50)"
            class="transition-[stroke-dashoffset] duration-100" />
        </svg>
      {/if}

      {#if !cameraOk}
        <div class="absolute inset-0 grid place-items-center p-8 text-center text-white/90">
          <div>
            <Icon name="camera" size={40} class="mx-auto mb-3 opacity-60" />
            <p class="font-bold">Camera not available</p>
            <p class="mt-1 text-sm text-white/70">{cameraError} Use the photo button to grade an image from this device.</p>
          </div>
        </div>
      {/if}

      {#if hint}
        <div class="absolute inset-x-0 bottom-3 flex justify-center px-3">
          <span class="rounded-full bg-black/55 px-3 py-1.5 text-xs font-medium text-white backdrop-blur">{hint}</span>
        </div>
      {/if}

      <button
        class="absolute top-3 left-3 chip py-1 backdrop-blur {app.settings.auto ? 'bg-amber text-brand-900' : 'bg-black/45 text-white'}"
        onclick={toggleAuto} aria-pressed={app.settings.auto}
      >
        <Icon name="bolt" size={12} /> Auto {app.settings.auto ? 'on' : 'off'}
      </button>
    </div>
  </div>

  <!-- Thumb-reach controls -->
  <div class="flex flex-1 items-center justify-around px-6">
    <button class="grid h-12 w-12 place-items-center rounded-full border border-line bg-white text-brand-700 shadow-sm"
      onclick={() => fileInput.click()} aria-label="Pick photo">
      <Icon name="image" />
    </button>
    <input bind:this={fileInput} type="file" accept="image/*" hidden onchange={pickPhoto} />

    <button
      class="grid h-20 w-20 place-items-center rounded-full border-4 border-brand-700 bg-white shadow-md transition active:scale-95 disabled:opacity-40"
      onclick={shutter} disabled={!cameraOk || app.model.status !== 'ready' || busy} aria-label="Capture"
    >
      <span class="h-14 w-14 rounded-full bg-brand-700 {busy ? 'animate-pulse' : ''}"></span>
    </button>

    <button class="grid h-12 w-12 place-items-center rounded-full border border-line bg-white text-brand-700 shadow-sm disabled:opacity-40"
      onclick={() => camera.flip().catch(() => toast('Could not switch camera'))} disabled={!cameraOk} aria-label="Switch camera">
      <Icon name="flip" />
    </button>
  </div>

  {#if app.model.status === 'error'}
    <p class="mx-4 mb-3 rounded-xl bg-red-50 p-3 text-center text-sm text-red-700">
      No model yet. Add <code>model/model.onnx</code> or load one in Settings.
    </p>
  {/if}
</div>

{#if result}
  <ResultSheet {result} showRaw={app.settings.showRaw} model={grader.info} onRetake={retake} onSave={save} onClose={discard} />
{/if}
