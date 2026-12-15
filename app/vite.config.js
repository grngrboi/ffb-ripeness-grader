import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import tailwindcss from '@tailwindcss/vite';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  // Relative paths, so dist/ works from any folder or sub-path (e.g. GitHub Pages).
  base: './',
  plugins: [
    svelte(),
    tailwindcss(),
    VitePWA({
      // Show a "new version" banner instead of reloading under the user's thumb.
      registerType: 'prompt',
      manifest: {
        name: 'FFB Ripeness Grader',
        short_name: 'FFB Grader',
        description: 'Offline oil palm fresh fruit bunch ripeness grading, on this device.',
        id: './',
        start_url: './',
        scope: './',
        display: 'standalone',
        orientation: 'portrait',
        background_color: '#f4f6f2',
        theme_color: '#1f3d2b',
        categories: ['productivity', 'utilities'],
        icons: [
          { src: 'icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: 'icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: 'icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // Precache everything the app needs offline, model and ONNX Runtime included.
        // A rebuild after replacing public/model/* gives the model a new revision,
        // so installed copies pick it up through the update banner.
        globPatterns: ['**/*.{html,js,mjs,css,wasm,png,svg,webmanifest,onnx,json}'],
        // Workbox skips files over 2 MB by default; ORT's .wasm is ~14 MB, model ~6 MB.
        maximumFileSizeToCacheInBytes: 40 * 1024 * 1024,
        navigateFallback: 'index.html',
        cleanupOutdatedCaches: true,
      },
    }),
  ],
  // ONNX Runtime Web loads its .wasm itself; don't let Vite pre-bundle it.
  optimizeDeps: { exclude: ['onnxruntime-web'] },
  define: { __APP_VERSION__: JSON.stringify(process.env.npm_package_version || '0.2.0') },
  test: { environment: 'node' },
});
