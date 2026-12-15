<script>
  import Icon from './Icon.svelte';
  import { app } from '../lib/app.svelte.js';
  let { historyCount = 0 } = $props();
  const tabs = [
    { view: 'grade', label: 'Grade', malay: 'Gred', icon: 'camera' },
    { view: 'history', label: 'History', malay: 'Sejarah', icon: 'list' },
    { view: 'settings', label: 'Settings', malay: 'Tetapan', icon: 'settings' },
  ];
</script>

<nav class="pb-safe grid grid-cols-3 border-t border-line bg-white/95 backdrop-blur" aria-label="Main">
  {#each tabs as t (t.view)}
    <button
      class="relative flex flex-col items-center gap-0.5 pt-2 text-[11px] font-semibold transition
        {app.view === t.view ? 'text-brand-700' : 'text-muted'}"
      aria-current={app.view === t.view ? 'page' : undefined}
      onclick={() => (app.view = t.view)}
    >
      <span class="rounded-full px-5 py-1 transition {app.view === t.view ? 'bg-brand-100' : ''}">
        <Icon name={t.icon} />
      </span>
      {t.label}
      {#if t.view === 'history' && historyCount}
        <span class="absolute top-1 left-1/2 ml-3 rounded-full bg-amber px-1.5 text-[10px] leading-4 text-white">{historyCount}</span>
      {/if}
    </button>
  {/each}
</nav>
