<script>
  import { onMount } from 'svelte';
  import { app, boot, store } from './lib/app.svelte.js';
  import TabBar from './components/TabBar.svelte';
  import UpdateBanner from './components/UpdateBanner.svelte';
  import Icon from './components/Icon.svelte';
  import GradeScreen from './screens/GradeScreen.svelte';
  import HistoryScreen from './screens/HistoryScreen.svelte';
  import SettingsScreen from './screens/SettingsScreen.svelte';

  const titles = {
    grade: ['Grade a bunch', 'Gred tandan'],
    history: ['History', 'Sejarah'],
    settings: ['Model & settings', 'Model & tetapan'],
  };

  let pending = $state(0);
  onMount(() => { boot(); });
  $effect(() => {
    app.historyVersion; // reload count after saves/deletes
    store.pendingSync().then(l => { pending = l.length; });
  });
</script>

<div class="mx-auto flex h-dvh max-w-md flex-col bg-paper">
  <header class="pt-safe flex items-center justify-between gap-2 px-4 pb-2">
    <div class="leading-tight">
      <h1 class="text-lg font-extrabold tracking-tight">{titles[app.view][0]}</h1>
      <p class="text-xs text-muted">{titles[app.view][1]}</p>
    </div>
    <div class="flex items-center gap-1.5">
      {#if !app.online}
        <span class="chip bg-amber/20 text-[#8a5a12]"><Icon name="wifiOff" size={12} />Offline</span>
      {/if}
      {#if app.model.status === 'ready'}
        <span class="chip bg-brand-100 text-brand-700" title={app.model.info?.name}><Icon name="chip" size={12} />{app.model.info?.names.length}-class</span>
      {:else if app.model.status === 'loading'}
        <span class="chip animate-pulse bg-line text-muted">Loading model…</span>
      {:else}
        <span class="chip bg-red-100 text-red-700">No model</span>
      {/if}
    </div>
  </header>

  <main class="relative min-h-0 flex-1">
    {#if app.view === 'grade'}
      <GradeScreen />
    {:else if app.view === 'history'}
      <HistoryScreen />
    {:else}
      <SettingsScreen />
    {/if}
  </main>

  <UpdateBanner />
  <TabBar historyCount={pending} />

  {#if app.toast}
    <div class="pointer-events-none fixed inset-x-0 bottom-28 z-50 flex justify-center px-6" role="status">
      <div class="rounded-full bg-brand-900/90 px-4 py-2 text-sm font-medium text-white shadow-lg">{app.toast}</div>
    </div>
  {/if}
</div>
