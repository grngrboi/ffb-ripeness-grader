# FFB Ripeness Grader: YOLO26n-cls prototype (PWA)

An installable web app (PWA) that grades an oil palm fresh fruit bunch from the
camera, fully on the device and offline. It runs your trained YOLO26n-cls model
in the browser with ONNX Runtime Web, auto-captures a still when the bunch is
held steady, and shows the grade, the confidence level (high/medium/low) and
the model's probability for every grade on the same screen.

```
yolo26n_pwa/
├── README.md              this guide
├── serve.py               runs the app on http://localhost:8000
├── training/
│   ├── prepare_dataset.py  1_MAIN_hadeemadadum_4class -> train/val/test folders
│   ├── train.py            trains YOLO26n-cls (or YOLOv8n-cls)
│   ├── evaluate.py         precision/recall/F1, macro F1, confusion matrix
│   ├── export_for_pwa.py   best.pt -> app/model/model.onnx + model.json
│   └── train_sovernstack.ipynb  all of the above on a SovernStack GPU
├── ffb_training.zip       scripts + prepared dataset, to upload to SovernStack
└── app/                   the PWA (static files, no build step)
    ├── index.html, styles.css, sw.js, manifest.webmanifest
    ├── js/                 app.js, classifier.js, camera.js, grades.js, store.js
    ├── model/              model.onnx + model.json  <- your model goes here
    ├── icons/
    └── vendor/ort/         ONNX Runtime Web 1.31.1 (bundled for offline use)
```

> The `app/model/model.onnx` that ships now is a **stand-in** trained on
> synthetic colour patches, only so the app runs before your model exists. Its
> grades mean nothing. The app shows its name as "STAND-IN". Step 5 replaces it.

---

## Part A: Train your model (Windows)

All commands are for **Command Prompt** or **PowerShell**, run from
`04_Program\yolo26n_pwa\training`.

### 1. Set up Python (once)

1. Install **Python 3.12** from python.org (tick "Add python.exe to PATH").
   3.12 is the safe choice for PyTorch + Ultralytics on Windows.
2. Create and activate a virtual environment:
   ```bat
   cd "C:\Users\Jeremmy\Desktop\UNIMAS\ACADEMIC\Y4S1\FYP\04_Program\yolo26n_pwa\training"
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   ```
   (PowerShell: `.venv\Scripts\Activate.ps1`. If it is blocked, run
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.)
3. **NVIDIA GPU?** Run `nvidia-smi`. If it prints a table, install the CUDA
   build of PyTorch first, using the command that the selector at
   https://pytorch.org/get-started/locally/ gives you (Windows, Pip, CUDA).
   No NVIDIA GPU: skip this, CPU works for this dataset.
4. Install Ultralytics and the export tools:
   ```bat
   pip install -U ultralytics onnx onnxslim onnxruntime
   yolo version
   ```
   You need **8.4.0 or newer** (YOLO26 arrived in 8.4). Tested with 8.4.231.
5. Check the GPU is seen (optional):
   `python -c "import torch; print(torch.cuda.is_available())"` should print `True`.

### 2. Prepare the dataset split

Ultralytics classification wants `train/<class>/`, `val/<class>/`, `test/<class>/`
folders. This script copies the images using the dataset's own
`train.csv`/`valid.csv`/`test.csv`, so the split matches the README (598/170/89).
The original `05_Datasets` folder is not changed.

```bat
python prepare_dataset.py --src "..\..\..\05_Datasets\1_MAIN_hadeemadadum_4class" --out datasets\ffb4
```

Expected output:

```
split    Over-ripe     Ripe  Under-ripe    Unripe   total
train           78      161         233       126     598
val             22       46          66        36     170
test            12       24          35        18      89
```

### 3. Train YOLO26n-cls (main model)

```bat
:: CPU
python train.py
:: NVIDIA GPU
python train.py --device 0
```

What it does: starts from ImageNet-pretrained `yolo26n-cls.pt` (downloaded the
first time), trains up to 100 epochs at 224×224, stops early if validation
accuracy hasn't improved for 20 epochs, then scores the **test** split once.

- Time: roughly 15 to 60 min on a laptop CPU, a few minutes on a GPU.
- Out of memory: add `--batch 16`. Windows "DataLoader worker" errors: add `--workers 0`.
- At the end it prints `TEST top-1 accuracy` and the path of `best.pt`, e.g.
  `training\runs\yolo26n_cls\weights\best.pt`. Running again makes
  `yolo26n_cls2`, `yolo26n_cls3`… so nothing is overwritten.
- For your report, `runs\yolo26n_cls\` holds `results.csv` (loss/accuracy per
  epoch), `results.png` and the confusion matrices.

### 4. Evaluate (macro F1 for the ADR comparison)

```bat
python evaluate.py runs\yolo26n_cls\weights\best.pt
```

Prints precision, recall and F1 per grade, accuracy, **macro F1** and the
confusion matrix for the test split, and saves per-image results to
`runs\yolo26n_cls\eval_test.csv`. Use `--split val` for validation numbers.

**Backup model (YOLOv8n-cls)**, same data and settings:

```bat
python train.py --model yolov8n-cls.pt --name yolov8n_cls
python evaluate.py runs\yolov8n_cls\weights\best.pt
```

Your ADR rule: switch to YOLOv8n-cls only if it beats YOLO26n-cls by more than
2 percentage points of validation macro F1 (`--split val`).

### 5. Export into the app

```bat
python export_for_pwa.py runs\yolo26n_cls\weights\best.pt --label "YOLO26n-cls"
```

This writes `app\model\model.onnx` and `app\model\model.json` (class names,
input size, model name) and replaces the stand-in. That is all the app needs.

Plug-and-play details:
- Any Ultralytics **classification** model works (YOLO26n/s/m-cls, YOLOv8n-cls,
  other image sizes, other class lists). Class names are read from the model,
  so nothing in the app code changes.
- A plain `yolo export model=best.pt format=onnx` file also works: the app reads
  the class names and image size from the ONNX metadata.
- On a phone you can also open **Model & settings → Load .onnx from this
  device** to try a model without redeploying. It is remembered offline.

### Alternative: train on a SovernStack GPU (Jupyter)

Steps 1 to 5 can run on a SovernStack GPU instead of your laptop.

1. `ffb_training.zip` in this folder already holds the four scripts plus the
   prepared `datasets\ffb4` split (861 files, about 131 MB). If you change the
   dataset, rerun step 2 and rebuild the zip.
2. In the SovernStack dashboard: **Jupyter Notebook → Quick Launch**.
3. In JupyterLab, drag `ffb_training.zip` and `training\train_sovernstack.ipynb`
   into the file panel on the left, then open the notebook.
4. Run the cells top to bottom. It checks the GPU, installs Ultralytics,
   trains YOLO26n-cls and YOLOv8n-cls, evaluates both (val + test), exports
   both to ONNX and packs `ffb/results.zip`.
5. Right-click `ffb/results.zip` → **Download**, unzip it into this folder,
   and copy `pwa_export\yolo26n\model\*` into `app\model\`.
6. **Stop the cluster** in the dashboard afterwards, because billing is per hour.

---

## Part B: Run the app

### On your PC

```bat
cd ..
python serve.py
```

Open **http://localhost:8000** in Chrome or Edge. Allow the camera. Desktop
webcams work because `localhost` counts as secure. No webcam: use **Pick photo**
with images from `05_Datasets`.

### Open it on a phone (needs HTTPS)

Phone browsers only allow the camera on **https://** pages, so
`http://<your-PC-IP>:8000` will load but show "Camera needs HTTPS". Put the
`app` folder on any free static HTTPS host:

- **Netlify Drop** (easiest): go to https://app.netlify.com/drop and drag the
  `app` folder onto the page. You get an `https://….netlify.app` link.
- **GitHub Pages**: push the `app` folder's contents to a repo, then Settings →
  Pages → deploy from branch.

The app is about 21 MB (15 MB of it is the ONNX Runtime engine, 6 MB the model);
it downloads once and is then cached.

### Install it and use it offline

- **Android (Chrome)**: open the link → ⋮ menu → **Install app** / **Add to Home screen**.
- **iPhone/iPad (Safari)**: open the link → Share → **Add to Home Screen**.
- **Windows/Mac (Chrome/Edge)**: install icon in the address bar.

Open it once while online so everything is cached. After that it works in
airplane mode: grading, history and CSV export all stay on the device
(IndexedDB). The top bar shows Online/Offline.

### Using it

1. Fit **one bunch** inside the dashed square (only the square is graded).
2. Hold still. The ring fills and it auto-captures after ~1.2 s. Turn
   **Auto-capture** off to use the **Capture** button instead.
3. The result shows the grade (with the Malay grader term), the confidence
   level, and the probability for all four grades.
4. **Low confidence** asks for a retake. After two low-confidence retakes the
   bunch can be saved as an **uncertain grade** (as defined in CONTEXT.md).
5. **History** lists saved grades with thumbnails; **Export CSV** downloads them.

Defaults you can change in **Model & settings**: high ≥ 80 %, medium ≥ 60 %,
low below that; hold-steady time and motion tolerance for auto-capture.
The 80/60 cut-offs are placeholders until you calibrate them on validation data.

### Updating an installed app

After you change any app file or export a new model and redeploy, open
`app\sw.js` and bump `VERSION` (e.g. `ffb-grader-v2`). Installed copies pick up
the change the next time they're opened online (or tap **Check for app update**).
The model is fetched network-first, so a new `model.onnx` is used whenever the
phone is online, even without a version bump.

---

## How it matches the training pipeline

Inference in the browser repeats Ultralytics' classification preprocessing:
centre square crop → resize to the model's input size → RGB → divide by 255 →
CHW float tensor. The ONNX export already contains the softmax, so the output
is the probability per class. Checked against Ultralytics' own prediction on
the same image: probabilities agree to within about 0.3 percentage points
(the small gap is the browser's resize filter).

## Not in this prototype yet

- Sync of saved grades to the web app / supervisor dashboard (each record has
  `synced: false` ready for it).
- HSV ripe-area percentage beside the grade (left out on purpose for now).
- Rejecting non-bunch photos (the classifier always picks one of the four grades).
- Calibrated confidence levels (thresholds are fixed for now).
