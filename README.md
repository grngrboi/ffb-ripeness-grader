# FFB Ripeness Grader

Final Year Project (UNIMAS, 2026/27): web-based oil palm fresh fruit bunch (FFB)
ripeness grading using YOLO image classification, running offline on the phone.

| Folder | What it is | Chapter 3 |
|---|---|---|
| [`app/`](app/) | Phone app: offline PWA (Svelte 5, Vite, Tailwind CSS, vite-plugin-pwa, ONNX Runtime Web). Iteration 1 release. | 3.7.5, 3.7.7 |
| [`training/`](training/) | YOLO26n-cls / YOLOv8n-cls training, evaluation and export into the app | 3.4, 3.6 |
| [`baseline/`](baseline/) | HSV ripe-area method of Wang et al. (2024), reproduced and calibrated (Test A) | 3.5 |
| [`archive/yolo26n_pwa_app/`](archive/yolo26n_pwa_app/) | First vanilla-JS spike of the phone app, kept for reference | 3.2.3 |
| [`docs/adr/`](docs/adr/) | Architecture decision records | |
| [`CONTEXT.md`](CONTEXT.md) | Project glossary (grade, confidence level, uncertain grade, inspection, …) | |

Not in the repo: datasets (`05_Datasets`), trained weights (`*.pt`), training runs,
and the report chapters. They are large or not ours to publish.

## How the work is run (XP, Chapter 3.2)

- **Planning game:** user stories (FR-01 to FR-20) are GitHub Issues, labelled by
  iteration and MoSCoW priority, on the project board.
- **Small releases:** each iteration ends with a tagged release (`iteration-1`, …)
  that is demonstrated to the supervisor, a grader and a farmer. Review notes go
  in `06_SV_Meetings`.
- **Design:** screens for upcoming iterations are drawn first as low-fidelity
  wireframes in Figma, then built.
- **Test-first + continuous integration:** GitHub Actions runs the app's unit
  tests and build, and checks the Python scripts compile, on every push and pull request.
- **Branches:** one short-lived branch per story (`fr-02-two-view-capture`),
  merged into `main` when the checks pass.

## Quick start

```bat
cd app
npm install
npm test
npm run build && npm run preview
```

Training: see [`training/README.md`](training/README.md). Baseline: see [`baseline/README.md`](baseline/README.md).
