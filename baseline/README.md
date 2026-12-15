# HSV ripeness baseline — reimplementation of Wang et al. (2024)

Python port of the colour method in:

> Wang, H. H., Wang, Y. C., Wee, B. L., & Sim, S. W. (2024). Novel feature extraction for oil palm bunches classification. *JARASET, 34*(1), 350–360. https://doi.org/10.37934/araset.34.1.350360

The original was MATLAB. This is rebuilt from the paper's text and code excerpts and is used as **Test A (baseline)** in the FYP. It is not the authors' code.

## Install

```
pip install numpy scipy scikit-image pillow
```

## Use

One bunch (front and back photos, averaged as in the paper):

```
python hsv_baseline.py front.jpg back.jpg --panels --out results/
```

A whole labelled set, with accuracy, confusion matrix and per-grade precision/recall:

```
python hsv_baseline.py --batch labels.csv --out results/ --panels
```

`labels.csv` (paths relative to the CSV; `back` and `label` optional):

```
id,front,back,label
b1,img/b1_front.jpg,img/b1_back.jpg,unripe
b2,img/b2_front.jpg,img/b2_back.jpg,ripe
```

Labels: `unripe`, `under ripe`, `ripe`, `over ripe` (hyphen/underscore/no-space forms accepted).

Outputs: `results.csv` (front %, back %, average %, predicted, manual, status), `summary.json` (parameters and evaluation), and optional panels (original | extracted bunch | ripe region).

## Calibrate and test automatically (recommended)

Wang et al. set their saturation threshold from 30 sample bunches of **their own** photos (§4). Using their 0.68 on other photos copies the number, not the procedure. One command repeats the procedure on your photos:

```
python hsv_baseline.py run --data archive            # folder with one subfolder per grade
python hsv_baseline.py run --data labels.csv         # or a labels.csv (front/back pairs)
```

It splits the bunches into 30 for calibration and the rest for testing (by bunch, fixed seed). It then tries every combination of colour settings and grade cut-offs on the 30, keeps the best, and grades the test bunches twice:

- **Test A1**: the paper's settings, exactly as published
- **Test A2**: the calibrated settings, still the paper's method with its knobs set the paper's way

Output in `results_run/`:

- `report.md`: plain-language results, paper against calibrated settings, and photos worth a look
- `baseline_settings.json`: the calibrated settings. Every value has a plain name ("how_strong_the_colour", "ignore dark pixels"), a one-line explanation and the paper's value beside it. Edit it by hand if you like; the plain-language fields are what is read back.
- `results_A1.csv`, `results_A2.csv`, `summary.json`: the numbers for the report

Other uses:

```
python hsv_baseline.py calibrate --data mydata --out cal     # only make the settings file
python hsv_baseline.py run --data mydata --settings cal/baseline_settings.json   # test with saved settings
python hsv_baseline.py --batch labels.csv --settings cal/baseline_settings.json   # old batch mode with saved settings
```

With `--settings`, the bunches used for calibration are left out of the test automatically. In the GUI, the same flow is the **Auto-calibrate and test** button on "Check many photos". There, the default source is **Choose photos**: multi-select any photos (no CSV needed). Each photo counts as one bunch, and its grade is taken from its folder name when that is a grade name such as `Masak`. Photos are graded one by one, the current photo is shown with its ripe areas highlighted, and clicking a row shows that photo again. Use a labels.csv only when photos come in front/back pairs. **Load a settings file…** and **Back to the study's settings** are under Advanced settings.

Calibration changes only the values of the method's existing settings: hue, saturation and brightness ranges, and the Table 1 cut-offs. The hue range may wrap round through red (`h_low > h_high`). A grade with no calibration photos gets a zero-width band and is never predicted.

Two additions apply to every run (both marked NOT IN PAPER in the code):

- **Letterbox bars.** Flat black or white bars at the photo edges are cut off before the bunch is found.
- **Photo warnings.** A photo where the bunch touches the edge a lot, or where nearly the whole photo was taken as the bunch, is flagged in the `check` column and in the report. These photos usually show several bunches or a lot of ground. The flag never changes the grade.

## GUI

```
python hsv_gui.py
```

Interactive tester over the same functions: open a front (and optional back) photo, drag the HSV thresholds and watch the extracted bunch, the ripe region, the ripe % and the grade update live; or run a whole `labels.csv` and get the table, accuracy, confusion matrix and per-grade precision/recall. The bunch mask is cached, so only steps 3–4 re-run while a slider moves. "Copy result as JSON" gives you a reproducible record including every parameter.

## A folder-per-class dataset

`make_labels.py` turns `dataset/<grade>/*.jpg` into a `labels.csv`. Malay folder names (`Belum Masak`, `Masak`, `Terlalu Masak`, `Kurang Masak`) and the English grades are recognised; anything else needs `--map`.

```
python make_labels.py archive --out labels.csv
python hsv_baseline.py --batch labels.csv --out results_full --max-size 1600
```

Each image becomes one bunch with an empty `back`, so the average is that single photo's %. Use `--pair _front _back` if your own photos come in pairs, `--limit N` for a quick trial, `--map "Folder=grade"` for other folder names.

### `--max-size`: resolution normalisation

The structuring element is 0.5% of the image size, so a 12 MP photo gets an 81×81 disk and SciPy's erosion takes **~100 s for that one photo** — on a mixed-resolution set this dominates everything. `--max-size PX` shrinks the long edge first (0 = native, the paper's behaviour). Measured on two 12 MP photos:

| long edge | ripe % drift | time per photo |
|---|---|---|
| native | — | 100–130 s |
| 1600 px | ≤0.8 pp | 4–6 s |
| 1200 px | ≤1.2 pp | 2–3 s |
| 1024 px | ≤1.5 pp | ~2 s |

The grade did not change at any of these. Photos already below the limit are untouched. The value is written into `summary.json`, so state it in the report alongside the thresholds. 1600 px is the default in the GUI.

## Test B: same method on the YOLOv8 cut-out

Add `front_mask` and `back_mask` columns pointing to binary mask images (white = fruit) from YOLOv8. Background removal is then skipped and everything else is identical, so A vs B isolates the effect of the cut-out. In Python:

```python
from hsv_baseline import HSVParams, load_rgb, analyse_image, classify
bunch, ripe, pct = analyse_image(load_rgb("img.jpg"), HSVParams(), fruit_mask=yolo_mask)
```

## What comes from the paper and what doesn't

| Step | From the paper | Filled in here (state this in your report) |
|---|---|---|
| Background removal | grayscale → binary → dilation, erosion, reconstruction, hole fill (§3.2) | Otsu threshold (MATLAB `imbinarize` default); auto polarity; disk size 0.5% of image; keep largest object |
| Colour space | HSV, MATLAB `rgb2hsv` ranges [0,1] (§3.3) | `skimage.color.rgb2hsv`, same ranges |
| Ripe mask | H & S & V masks; saturation is the deciding channel (§3.3) | S = **0.68–1.0** (§4; §3.5 says 0.65). H and V thresholds are named in their code but no values are given → full range |
| Ripe % | sum of ripe region areas / whole-bunch area × 100 (§3.3 code) | — |
| Two sides | average of front and back (Table 2) | — |
| Grades | ≤20 unripe, 21–45 under ripe, 46–65 ripe, >65 over ripe (Table 1) | Gaps closed as ≤20 / ≤45 / ≤65 / above |

Tune `--s-low`, `--h-range`, `--v-range` on a calibration subset of **your** photos (the paper used 30 samples), then freeze them before testing.

## Check against the paper's Table 2

`python verify_table2.py` applies Table 1 to the paper's 50 published averages.

- The averages are internally consistent (each = (front + back)/2).
- The paper's status column gives 43/50 = **86%**. Applying Table 1 to the same averages gives **96%**.
- 9 rows disagree. Seven rows marked *Misclassified* fall inside the correct Table 1 range (e.g. no. 44, 62.03%, ripe), and two marked *OK* do not (no. 28, 44.82%, and no. 29, 41.81%, both ripe by hand but under ripe by Table 1).
- The abstract says 85%; the results section says 86%.

So the 86% cannot be reproduced from the paper's own tables. Report the baseline as **your rerun on your dataset**, cite the published 86% as their reported figure, and mention the discrepancy neutrally. It also strengthens your Problem Statement point that only overall accuracy was reported.

## Files

- `hsv_baseline.py` — the method, CLI, batch evaluation
- `hsv_gui.py` — interactive desktop tester (Tkinter)
- `make_labels.py` — build `labels.csv` from a folder-per-class dataset
- `verify_table2.py` — consistency check against the paper's Table 2
- `sample/` — three synthetic test bunches to confirm the pipeline runs (not real fruit)
- `archive/` — 1380 real photos in three Malay-named class folders (see below)

## About `archive/`

460 `Belum Masak` + 460 `Masak` + 460 `Terlalu Masak`, one photo per bunch, 14 distinct resolutions from 299×299 up to 4160 px (173 photos exceed 1200 px). Two things to state in the report:

- **Only three of the paper's four grades are present** — there is no *under ripe* folder. Table 1 can still predict *under ripe*, so every such prediction is counted an error and *under ripe* recall is undefined. `make_labels.py` warns about this.
- **`Masak`/`Belum Masak`/`Terlalu Masak` are taken as ripe/unripe/over ripe.** That mapping is an assumption about the dataset's labelling, not something the paper or the folder names define precisely.
