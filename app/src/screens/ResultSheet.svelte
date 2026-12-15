<script>
  import { fly, fade } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import Icon from '../components/Icon.svelte';
  import { MAX_RETAKES } from '../lib/grading/grader.js';

  let { result, showRaw, model, onRetake, onSave, onClose } = $props();

  const levelStyle = {
    high: 'bg-emerald-100 text-emerald-800',
    medium: 'bg-amber/25 text-[#7a4d0c]',
    low: 'bg-red-100 text-red-700',
  };
  const levelMalay = { high: 'Tinggi', medium: 'Sederhana', low: 'Rendah' };
  const pct = p => `${(p * 100).toFixed(1)}%`;
</script>

<div class="absolute inset-0 z-10 bg-black/10" transition:fade={{ duration: 150 }} aria-hidden="true"></div>
<section
  class="absolute inset-x-0 bottom-0 z-20 rounded-t-3xl bg-white px-5 pt-3 pb-5 shadow-[0_-10px_30px_rgba(0,0,0,.15)]"
  transition:fly={{ y: 300, duration: 260, easing: cubicOut }}
  aria-label="Grade result"
>
  <div class="mx-auto mb-3 h-1 w-10 rounded-full bg-line"></div>

  <div class="flex items-start justify-between gap-3">
    <div>
      <p class="text-xs font-semibold tracking-wide text-muted uppercase">Grade · Gred</p>
      <p class="text-4xl leading-tight font-black" style="color: var(--color-{result.category.key})">{result.category.label}</p>
      <p class="text-sm text-muted">
        {result.category.malay}{#if result.uncertain} · likely {result.likely.label} ({result.likely.malay}){/if}
      </p>
    </div>
    <div class="flex flex-col items-end gap-2">
      <button class="text-muted" onclick={onClose} aria-label="Discard and grade another bunch"><Icon name="x" size={20} /></button>
      <span class="chip px-3 py-1 {levelStyle[result.level]}">
        {result.level[0].toUpperCase() + result.level.slice(1)} confidence · {levelMalay[result.level]}
      </span>
    </div>
  </div>

  {#if result.uncertain}
    <p class="mt-3 rounded-xl bg-amber/15 p-3 text-sm text-[#7a4d0c]">
      Still low confidence after {MAX_RETAKES} retakes. It will be saved as uncertain; please decide the grade yourself.
    </p>
  {:else if result.level === 'low'}
    <p class="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-700">
      Low confidence. Retake from another angle or in better light (retake {result.lowAttempts} of {MAX_RETAKES}).
    </p>
  {/if}

  <div class="mt-4 space-y-2">
    {#each result.rows as r (r.className)}
      <div class="grid grid-cols-[88px_1fr_48px] items-center gap-2 text-sm">
        <span class="{r.top ? 'font-bold' : 'text-muted'} leading-tight">
          {r.category.label}<span class="block text-[10px] font-normal text-muted">{r.category.malay}</span>
        </span>
        <span class="h-2.5 overflow-hidden rounded-full bg-paper">
          <span class="block h-full origin-left rounded-full transition-[width] duration-500"
            style="width: {r.p * 100}%; background: var(--color-{r.category.key}, var(--color-uncertain))"></span>
        </span>
        <span class="text-right tabular-nums {r.top ? 'font-bold' : 'text-muted'}">{showRaw ? pct(r.p) : ''}</span>
      </div>
    {/each}
  </div>

  <p class="mt-3 text-[11px] text-muted">{model?.name} · {result.ms.toFixed(0)} ms on this device</p>

  <div class="mt-4 grid grid-cols-2 gap-3">
    <button class="btn flex-col gap-0 leading-tight" onclick={onRetake}>
      Retake<span class="text-[10px] font-medium opacity-70">Ambil semula</span>
    </button>
    <button class="btn btn-primary flex-col gap-0 leading-tight" onclick={onSave}>
      {result.uncertain ? 'Save as uncertain' : 'Save grade'}
      <span class="text-[10px] font-medium opacity-70">{result.uncertain ? 'Simpan sebagai tidak pasti' : 'Simpan gred'}</span>
    </button>
  </div>
</section>
