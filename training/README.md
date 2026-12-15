# Model training (YOLO26n-cls and YOLOv8n-cls)

Scripts that turn the main dataset into a trained, evaluated classifier and export
it into the phone app. Chapter 3, Sections 3.4 and 3.6.

| Script | Step |
|---|---|
| `prepare_dataset.py` | copies `05_Datasets\1_MAIN_hadeemadadum_4class` into train/val/test folders using the dataset's own split (598/170/89) |
| `train.py` | trains YOLO26n-cls (or YOLOv8n-cls with `--model`) |
| `evaluate.py` | precision, recall, F1, macro F1, confusion matrix |
| `export_for_pwa.py` | `best.pt` → `app/public/model/model.onnx` + `model.json` |
| `train_sovernstack.ipynb` | the same steps on a rented GPU |

`datasets/`, `runs/` and `*.pt` are not committed (see `.gitignore`); they are large and can be rebuilt.

## Train your model (Windows)

All commands are for **Command Prompt** or **PowerShell**, run from
`04_Program\training`.

### 1. Set up Python (once)

1. Install **Python 3.12** from python.org (tick "Add python.exe to PATH").
   3.12 is the safe choice for PyTorch + Ultralytics on Windows.
2. Create and activate a virtual environment:
   ```bat
   cd "C:\Users\Jeremmy\Desktop\UNIMAS\ACADEMIC\Y4S1\FYP\04_Program\training"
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
python prepare_dataset.py --src "..\..\05_Datasets\1_MAIN_hadeemadadum_4class" --out datasets\ffb4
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
cd ..\app
npm run build
```

This writes `app\public\model\model.onnx` and `app\public\model\model.json` (class names,
input size, model name) and replaces the stand-in. That is all the app needs.

Plug-and-play details:
- Any Ultralytics **classification** model works (YOLO26n/s/m-cls, YOLOv8n-cls,
  other image sizes, other class lists). Class names are read from the model,
  so nothing in the app code changes.
- A plain `yolo export model=best.pt format=onnx` file also works: the app reads
  the class names and image size from the ONNX metadata.
- On a phone you can also open **Settings → Load .onnx file** to try a model without redeploying. It is remembered offline.

### Alternative: train on a SovernStack GPU (Jupyter)

Steps 1 to 5 can run on a SovernStack GPU instead of your laptop.

1. `ffb_training.zip` (kept outside the repo because it holds the dataset) holds the four scripts plus the
   prepared `datasets\ffb4` split (861 files, about 131 MB). If you change the
   dataset, rerun step 2 and rebuild the zip.
2. In the SovernStack dashboard: **Jupyter Notebook → Quick Launch**.
3. In JupyterLab, drag `ffb_training.zip` and `training\train_sovernstack.ipynb`
   into the file panel on the left, then open the notebook.
4. Run the cells top to bottom. It checks the GPU, installs Ultralytics,
   trains YOLO26n-cls and YOLOv8n-cls, evaluates both (val + test), exports
   both to ONNX and packs `ffb/results.zip`.
5. Right-click `ffb/results.zip` → **Download**, unzip it into `04_Program\`,
   copy `pwa_export\yolo26n\model\*` into `app\public\model\`, then `npm run build` in `app\`.
6. **Stop the cluster** in the dashboard afterwards, because billing is per hour.

---
