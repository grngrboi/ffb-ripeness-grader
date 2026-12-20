# Hosting the app on Cloudflare

The phone app in `app/` is a fully static PWA: `npm run build` produces `app/dist/`
(about 21 MB, 14 files) and there is no server code. Grading runs on the phone with
ONNX Runtime Web, and inspections stay in the phone's IndexedDB. Any static HTTPS
host works, and Cloudflare's free plan fits it with room to spare.

## Does it fit the free plan?

Checked against Cloudflare's limits page on 20 Dec 2026:

| Limit (Workers Free, static assets) | Allowed | This app |
| --- | --- | --- |
| Largest single file | 25 MiB | 14.8 MB (`ort-wasm-simd-threaded-*.wasm`); model 6.2 MB |
| Files per deployment | 20,000 | 14 |
| Requests to static assets | free, unlimited | all requests are static |

If a future model grows past 25 MiB, it would need to move to R2 or be shrunk
(e.g. FP16 export). A YOLO nano classifier is nowhere near that.

## One-time setup (dashboard, about 10 minutes)

`app/wrangler.jsonc` already tells Cloudflare to serve `app/dist`, so the
dashboard only needs the repo and two commands.

1. Sign up or log in at dash.cloudflare.com (free plan, no card needed).
2. **Workers & Pages → Create → Import a repository** (Connect GitHub). Authorise
   the Cloudflare GitHub app for `grngrboi/ffb-ripeness-grader` only. Private
   repos are fine.
3. Settings:
   - Project name: `ffb-ripeness-grader`
   - Production branch: `main`
   - **Root directory: `app`**
   - Build command: `npm ci && npm run build`
   - Deploy command: `npx wrangler deploy` (the default)
   - Non-production branch deploy command: `npx wrangler versions upload` (default)
4. **Deploy.** The app goes live at
   `https://ffb-ripeness-grader.<your-subdomain>.workers.dev`.

After that, every push to `main` rebuilds and redeploys automatically. Pushes to
other branches get their own preview URL, so a branch can be tested on a phone
before it is merged. Installed phones see "A new version is ready" on next open.

## Manual deploy from the laptop (alternative)

```bat
cd "C:\Users\Jeremmy\Desktop\UNIMAS\ACADEMIC\Y4S1\FYP\04_Program\app"
npm run build
npx wrangler login      :: opens the browser once
npx wrangler deploy
```

## Optional extras

- **Custom domain:** Worker → Settings → Domains & Routes, if you own a domain
  added to Cloudflare. The `workers.dev` URL is enough for the FYP demo.
- **Faster grading (experiment):** ONNX Runtime can use several CPU threads when
  the page is cross-origin isolated. A `public/_headers` file with
  `Cross-Origin-Opener-Policy: same-origin` and
  `Cross-Origin-Embedder-Policy: require-corp` turns that on
  (`src/lib/grading/onnx-runtime.js` already checks `crossOriginIsolated`).
  Test it on a real phone before keeping it.
- **Access control:** the app is public by default. Cloudflare Access (free for
  small teams) can put an email login in front of it if needed.
