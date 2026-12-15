<script>
  import { app, saveSettings, toast, useModelFile, useBundledModel } from '../lib/app.svelte.js';
  import { Camera } from '../lib/camera.js';

  let fileInput = $state();
  // Local draft so half-typed numbers don't apply until saved.
  let draft = $state({ ...app.settings });
  $effect(() => { draft = { ...app.settings }; });

  async function save() {
    const hi = +draft.thHigh, med = +draft.thMed;
    if (!(hi > med && med >= 0 && hi <= 100)) return toast('"High" must be above "Medium"');
    await saveSettings({
      thHigh: hi, thMed: med,
      steadyMs: Math.max(300, +draft.steadyMs || 1200),
      motionTh: Math.max(1, +draft.motionTh || 10),
      showRaw: draft.showRaw,
    });
    toast('Settings saved · Tetapan disimpan');
  }

  async function pickModel() {
    const f = fileInput.files[0];
    fileInput.value = '';
    if (f) await useModelFile(f);
  }

  const info = $derived(app.model.info);
  const rows = $derived(info ? [
    ['Name', info.name], ['Classes', info.names.join(', ')], ['Input', `${info.imgsz} × ${info.imgsz}`],
    ['File', `${info.sizeMB} MB`], ['Source', info.source], ['Exported', info.exported],
    ['Ultralytics', info.ultralytics], ['Runtime', info.runtime],
  ] : [['Status', app.model.error || 'Loading…']]);

  const env = `Secure context: ${isSecureContext ? 'yes' : 'no'} · Camera: ${Camera.supported() ? 'yes' : 'no'} · Cross-origin isolated: ${self.crossOriginIsolated ? 'yes' : 'no'}`;
</script>

<div class="h-full space-y-3 overflow-y-auto px-3 pb-4">
  <section class="card p-4">
    <h2 class="font-bold">Current model</h2>
    <dl class="mt-2 grid grid-cols-[88px_1fr] gap-x-3 gap-y-1 text-sm">
      {#each rows as [k, v] (k)}
        <dt class="text-muted">{k}</dt><dd class="break-words">{v}</dd>
      {/each}
    </dl>
    {#if info?.name?.includes('STAND-IN')}
      <p class="mt-3 rounded-xl bg-amber/15 p-3 text-xs text-[#7a4d0c]">This is a stand-in model trained on synthetic colours. Its grades mean nothing until you export your trained model.</p>
    {/if}
    <div class="mt-3 grid grid-cols-2 gap-2">
      <button class="btn text-xs" onclick={() => fileInput.click()}>Load .onnx file</button>
      <button class="btn text-xs" onclick={useBundledModel}>Use bundled model</button>
    </div>
    <input bind:this={fileInput} type="file" accept=".onnx" hidden onchange={pickModel} />
  </section>

  <section class="card space-y-3 p-4">
    <div>
      <h2 class="font-bold">Confidence levels · Tahap keyakinan</h2>
      <p class="text-xs text-muted">Users see high, medium or low instead of a raw percentage. After two low-confidence retakes the bunch is saved as uncertain.</p>
    </div>
    <div class="grid grid-cols-2 gap-3">
      <label class="text-xs font-semibold text-muted">High from (%)<input class="field mt-1" type="number" min="0" max="100" bind:value={draft.thHigh} /></label>
      <label class="text-xs font-semibold text-muted">Medium from (%)<input class="field mt-1" type="number" min="0" max="100" bind:value={draft.thMed} /></label>
    </div>

    <h2 class="pt-2 font-bold">Auto-capture</h2>
    <div class="grid grid-cols-2 gap-3">
      <label class="text-xs font-semibold text-muted">Hold steady (ms)<input class="field mt-1" type="number" min="300" max="5000" step="100" bind:value={draft.steadyMs} /></label>
      <label class="text-xs font-semibold text-muted">Motion tolerance<input class="field mt-1" type="number" min="1" max="40" bind:value={draft.motionTh} /></label>
    </div>

    <label class="flex items-center justify-between rounded-xl bg-paper px-3 py-2.5 text-sm font-medium">
      Show % beside each grade
      <input type="checkbox" class="h-5 w-5 accent-brand-700" bind:checked={draft.showRaw} />
    </label>

    <button class="btn btn-primary w-full" onclick={save}>Save settings</button>
  </section>

  <section class="card p-4 text-xs text-muted">
    <h2 class="mb-1 text-sm font-bold text-brand-900">About</h2>
    <p>Prototype for the FYP "Web-based oil palm FFB ripeness grading using YOLO image classification". Grading runs fully on this device; no photo leaves the phone. Install it from the browser menu ("Add to Home screen" / "Install app") to use it offline.</p>
    <p class="mt-2">{env}</p>
    <p class="mt-1">App version {__APP_VERSION__}</p>
  </section>
</div>
