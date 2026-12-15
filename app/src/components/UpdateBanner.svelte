<script>
  import { useRegisterSW } from 'virtual:pwa-register/svelte';
  import Icon from './Icon.svelte';

  // Service worker from vite-plugin-pwa. needRefresh turns true when a new
  // build (new app code or a new model) has been downloaded in the background.
  const { needRefresh, offlineReady, updateServiceWorker } = useRegisterSW({
    onRegisteredSW(_url, reg) {
      // Check for updates every hour while the app is open and online.
      if (reg) setInterval(() => navigator.onLine && reg.update(), 60 * 60 * 1000);
    },
  });

  // The "ready offline" note only needs a moment on screen.
  $effect(() => {
    if ($offlineReady) { const t = setTimeout(() => offlineReady.set(false), 5000); return () => clearTimeout(t); }
  });
</script>

{#if $needRefresh}
  <div class="mx-3 mb-2 flex items-center gap-3 rounded-2xl bg-brand-700 px-4 py-3 text-sm text-white shadow-lg">
    <Icon name="refresh" size={18} />
    <span class="flex-1">A new version is ready. <span class="opacity-75">Versi baharu sedia.</span></span>
    <button class="rounded-lg bg-white px-3 py-1.5 font-bold text-brand-700" onclick={() => updateServiceWorker(true)}>Reload</button>
  </div>
{:else if $offlineReady}
  <div class="mx-3 mb-2 flex items-center gap-3 rounded-2xl bg-white px-4 py-3 text-sm shadow-lg ring-1 ring-line">
    <span class="flex-1">Ready to work offline. <span class="text-muted">Sedia digunakan tanpa internet.</span></span>
    <button class="text-muted" aria-label="Dismiss" onclick={() => offlineReady.set(false)}><Icon name="x" size={18} /></button>
  </div>
{/if}
