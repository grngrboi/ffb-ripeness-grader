<script>
  import { app, store, toast } from '../lib/app.svelte.js';
  import { categoryFor } from '../lib/grading/categories.js';
  import Icon from '../components/Icon.svelte';

  const ranges = [
    { key: 'today', label: 'Today', malay: 'Hari ini' },
    { key: 'week', label: '7 days', malay: '7 hari' },
    { key: 'all', label: 'All', malay: 'Semua' },
  ];
  let range = $state('today');
  let list = $state([]);
  let confirmClear = $state(false);

  function since(key) {
    const d = new Date(); d.setHours(0, 0, 0, 0);
    if (key === 'today') return d.getTime();
    if (key === 'week') return d.getTime() - 6 * 864e5;
    return 0;
  }

  $effect(() => {
    app.historyVersion;
    store.list({ since: since(range) }).then(l => { list = l; });
  });

  const tally = $derived(store.tally(list));
  const tiles = [
    { key: 'unripe', label: 'Unripe' }, { key: 'underripe', label: 'Under' },
    { key: 'ripe', label: 'Ripe' }, { key: 'overripe', label: 'Over' },
  ];

  async function remove(id) {
    await store.remove(id);
    app.historyVersion++;
  }

  async function clearAll() {
    if (!confirmClear) { confirmClear = true; setTimeout(() => (confirmClear = false), 3000); return; }
    confirmClear = false;
    await store.clear();
    app.historyVersion++;
    toast('History cleared');
  }

  async function exportCsv() {
    const all = await store.list({ since: since(range) });
    if (!all.length) return toast('Nothing to export');
    const blob = new Blob([store.toCsv(all)], { type: 'text/csv' });
    const a = Object.assign(document.createElement('a'), {
      href: URL.createObjectURL(blob), download: `ffb-grades-${new Date().toISOString().slice(0, 10)}.csv`,
    });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  const time = t => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const day = t => new Date(t).toLocaleDateString([], { day: 'numeric', month: 'short' });
</script>

<div class="flex h-full flex-col">
  <div class="mx-3 flex rounded-xl bg-line/60 p-1">
    {#each ranges as r (r.key)}
      <button class="flex-1 rounded-lg py-1.5 text-xs font-semibold transition {range === r.key ? 'bg-white text-brand-900 shadow-sm' : 'text-muted'}"
        onclick={() => (range = r.key)}>{r.label}</button>
    {/each}
  </div>

  <div class="mx-3 mt-3 grid grid-cols-4 gap-2">
    {#each tiles as t (t.key)}
      <div class="card px-1 py-2 text-center">
        <p class="text-xl font-black tabular-nums" style="color: var(--color-{t.key})">{tally[t.key]}</p>
        <p class="text-[10px] font-semibold text-muted">{t.label}</p>
      </div>
    {/each}
  </div>
  {#if tally.uncertain}
    <p class="mx-3 mt-2 text-xs text-muted">+ {tally.uncertain} uncertain</p>
  {/if}

  <div class="mx-3 mt-3 flex items-center justify-between">
    <p class="text-sm font-semibold">{list.length} {list.length === 1 ? 'bunch' : 'bunches'}</p>
    <div class="flex gap-2">
      <button class="chip bg-white py-1.5 ring-1 ring-line" onclick={exportCsv}><Icon name="download" size={13} />CSV</button>
      <button class="chip py-1.5 ring-1 {confirmClear ? 'bg-red-600 text-white ring-red-600' : 'bg-white text-red-700 ring-line'}" onclick={clearAll}>
        <Icon name="trash" size={13} />{confirmClear ? 'Tap again' : 'Clear'}
      </button>
    </div>
  </div>

  <ul class="mt-2 min-h-0 flex-1 space-y-2 overflow-y-auto px-3 pb-3">
    {#each list as r (r.id)}
      {@const c = r.uncertain ? { key: 'uncertain', label: 'Uncertain', malay: 'Tidak pasti' } : categoryFor(r.grade)}
      <li class="card flex items-center gap-3 p-2 pr-3">
        {#if r.thumb}
          <img src={r.thumb} alt="" class="h-12 w-12 flex-none rounded-xl object-cover" />
        {:else}
          <span class="h-12 w-12 flex-none rounded-xl bg-line"></span>
        {/if}
        <div class="min-w-0 flex-1">
          <p class="font-bold leading-tight" style="color: var(--color-{c.key})">
            {c.label} <span class="text-xs font-normal text-muted">{c.malay}</span>
          </p>
          <p class="truncate text-xs text-muted">
            {day(r.time)} {time(r.time)} · {r.level} confidence{app.settings.showRaw ? ` (${(r.topProb * 100).toFixed(0)}%)` : ''}{r.uncertain ? ` · likely ${categoryFor(r.grade).label}` : ''}
          </p>
        </div>
        <span class="h-2.5 w-2.5 flex-none rounded-full {r.synced ? 'bg-emerald-600' : 'bg-amber'}" title={r.synced ? 'Synced' : 'On this device only'}></span>
        <button class="text-muted/70 hover:text-red-600" onclick={() => remove(r.id)} aria-label="Delete"><Icon name="x" size={16} /></button>
      </li>
    {:else}
      <li class="py-16 text-center text-sm text-muted">
        <Icon name="list" size={36} class="mx-auto mb-2 opacity-40" />
        No grades saved {range === 'all' ? 'yet' : 'in this period'}.<br /><span class="text-xs">Tiada gred disimpan.</span>
      </li>
    {/each}
  </ul>
  <p class="pb-2 text-center text-[10px] text-muted">
    <span class="mr-1 inline-block h-2 w-2 rounded-full bg-amber"></span>on this device
    <span class="mr-1 ml-3 inline-block h-2 w-2 rounded-full bg-emerald-600"></span>synced
  </p>
</div>
