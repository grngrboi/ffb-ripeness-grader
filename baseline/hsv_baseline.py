"""
Reimplementation of the HSV ripeness grading method from:

    Wang, H. H., Wang, Y. C., Wee, B. L., & Sim, S. W. (2024).
    Novel feature extraction for oil palm bunches classification.
    Journal of Advanced Research in Applied Sciences and Engineering
    Technology, 34(1), 350-360. https://doi.org/10.37934/araset.34.1.350360

The original was written in MATLAB. This is a Python port written from the
paper's description and code excerpts; it is a baseline (Test A), not the
authors' code. Where the paper does not give a value, the choice made here
is marked "NOT IN PAPER" so it can be stated honestly in the FYP report.

Pipeline (paper Sections 3.2-3.5):
  1. Background removal: grayscale -> binary -> dilation, erosion,
     reconstruction, hole filling -> whole-bunch mask.
  2. Convert the extracted bunch to HSV (MATLAB rgb2hsv: H, S, V in [0, 1]).
  3. Ripe mask = hueMask & saturationMask & valueMask, inside the bunch.
     Only the saturation range is given: 0.68-1.0 (Section 4).
  4. Ripe % = (sum of ripe region areas / whole bunch area) * 100.
  5. Front and back photos: average the two percentages.
  6. Grade with Table 1: <=20 unripe, 21-45 under ripe, 46-65 ripe, >65 over ripe.

For Test B (colour method on the YOLOv8 cut-out), pass the YOLO mask as
`fruit_mask` and steps 1 is skipped; steps 2-6 stay identical.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from dataclasses import dataclass, asdict, field

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from skimage import color, filters, measure, morphology

CATEGORIES = ["unripe", "under ripe", "ripe", "over ripe"]


# --------------------------------------------------------------------------- #
# Parameters
# --------------------------------------------------------------------------- #
@dataclass
class HSVParams:
    # Section 4: "The threshold value used in this research is within the
    # range of 0.68-1.0". (Section 3.5 says 0.65-1.0; 0.68 is the value after
    # the 30-sample calibration, so it is the default.)
    s_low: float = 0.68
    s_high: float = 1.0
    # NOT IN PAPER: hue and value ranges are named in the code excerpt but no
    # numbers are given, and the paper says saturation is the deciding
    # channel. Full range = saturation-only, which matches the text.
    # Red sits at both ends of the hue circle, so h_low > h_high means the
    # range wraps round through red (h >= h_low or h <= h_high).
    h_low: float = 0.0
    h_high: float = 1.0
    v_low: float = 0.0
    v_high: float = 1.0
    # Table 1 boundaries. The table leaves gaps (20-21, 45-46, 65-66); here
    # they are closed as: x<=20 unripe, x<=45 under ripe, x<=65 ripe, else
    # over ripe. NOT IN PAPER: how the gaps were handled.
    unripe_max: float = 20.0
    underripe_max: float = 45.0
    ripe_max: float = 65.0
    # NOT IN PAPER: structuring element size for dilation/erosion and the
    # minimum object size. Scaled to image size at run time.
    morph_radius_frac: float = 0.005
    min_object_frac: float = 0.01
    # NOT IN PAPER: resolution normalisation. 0 = process photos at their
    # native size. Any other value shrinks the long edge to that many pixels
    # first. The paper does not state its capture resolution, and because the
    # structuring element is a fraction of the image size, a 12 MP photo gets
    # an 81x81 disk and takes ~100 s while a 416 px photo takes 0.2 s. On a
    # mixed-resolution set, normalising also makes the morphology comparable
    # across photos. The value used is recorded in summary.json.
    max_size: int = 0


# --------------------------------------------------------------------------- #
# Core steps
# --------------------------------------------------------------------------- #
def load_rgb(path: str) -> np.ndarray:
    """Load an image as float RGB in [0, 1]."""
    img = Image.open(path).convert("RGB")
    return np.asarray(img, dtype=np.float64) / 255.0


def fit_long_edge(rgb: np.ndarray, limit: int) -> np.ndarray:
    """Shrink so the long edge is `limit` px. No-op if already smaller."""
    h, w = rgb.shape[:2]
    if limit <= 0 or max(h, w) <= limit:
        return rgb
    img = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    img.thumbnail((limit, limit), Image.LANCZOS)
    return np.asarray(img, dtype=np.float64) / 255.0


def load_mask(path: str, shape) -> np.ndarray:
    """Read a binary mask (white = fruit) and match it to `shape` (H, W)."""
    m = Image.open(path).convert("L")
    if m.size != (shape[1], shape[0]):
        m = m.resize((shape[1], shape[0]), Image.NEAREST)
    return np.asarray(m) > 127


def content_box(rgb: np.ndarray, tol: float = 0.04) -> tuple[int, int, int, int]:
    """
    The photo without letterbox bars: (top, bottom, left, right).

    NOT IN PAPER: Wang et al. used plain photos. Some datasets pad photos to a
    square with flat black or white bars; left in, Otsu treats a bar as part
    of the bunch or of the background. A border row or column counts as a bar
    when it is near-black or near-white and almost uniform.
    """
    gray = color.rgb2gray(rgb)
    h, w = gray.shape

    def is_bar(line):
        m = line.mean()
        return line.std() < tol and (m < tol or m > 1 - tol)

    top, bottom, left, right = 0, h, 0, w
    while top < bottom - 1 and is_bar(gray[top]):
        top += 1
    while bottom - 1 > top and is_bar(gray[bottom - 1]):
        bottom -= 1
    while left < right - 1 and is_bar(gray[top:bottom, left]):
        left += 1
    while right - 1 > left and is_bar(gray[top:bottom, right - 1]):
        right -= 1
    # A photo that is mostly "bar" is just a dark or bright photo: keep it whole.
    if (bottom - top) * (right - left) < 0.3 * h * w:
        return 0, h, 0, w
    return top, bottom, left, right


def edge_share(mask: np.ndarray) -> float:
    """Share of the photo's border pixels that are inside `mask`."""
    edge = np.concatenate([mask[0, :], mask[-1, :], mask[:, 0], mask[:, -1]])
    return float(edge.mean())


def extract_bunch_mask(rgb: np.ndarray, p: HSVParams) -> np.ndarray:
    """
    Section 3.2: separate the bunch from the background.

    Paper: convert to binary, enhance with dilation, erosion and
    reconstruction, then fill small holes.
    NOT IN PAPER: the binarisation threshold. Otsu is used because it is
    MATLAB's imbinarize default. The polarity (bunch darker or lighter than
    the background) is chosen automatically: the side that touches the image
    border less is taken as the bunch. Letterbox bars are cut off first
    (content_box) and the mask is pasted back at full size.
    """
    top, bottom, left, right = content_box(rgb)
    if (top, bottom, left, right) != (0, rgb.shape[0], 0, rgb.shape[1]):
        full = np.zeros(rgb.shape[:2], dtype=bool)
        full[top:bottom, left:right] = extract_bunch_mask(rgb[top:bottom, left:right], p)
        return full
    gray = color.rgb2gray(rgb)
    t = filters.threshold_otsu(gray)
    cand_dark, cand_light = gray < t, gray >= t
    binary = cand_dark if edge_share(cand_dark) <= edge_share(cand_light) else cand_light

    r = max(1, int(round(p.morph_radius_frac * max(rgb.shape[:2]))))
    se = morphology.disk(r)
    binary = ndi.binary_dilation(binary, structure=se)
    binary = ndi.binary_erosion(binary, structure=se)

    # Morphological reconstruction (MATLAB imreconstruct): an opening by
    # reconstruction removes small specks without changing the bunch outline.
    eroded = ndi.binary_erosion(binary, structure=morphology.disk(r * 2))
    binary = morphology.reconstruction(eroded.astype(np.uint8),
                                       binary.astype(np.uint8),
                                       method="dilation").astype(bool)

    # Fill holes (paper: "small holes in the masked object that needed to be filled").
    binary = ndi.binary_fill_holes(binary)

    # Keep the largest object = the bunch.
    lab = measure.label(binary)
    if lab.max() == 0:
        return binary
    areas = np.bincount(lab.ravel())
    areas[0] = 0
    bunch = lab == areas.argmax()
    if bunch.sum() < p.min_object_frac * bunch.size:
        raise ValueError("No fruit bunch found: foreground too small. "
                         "Supply a mask with --mask, or check the photo.")
    return bunch


def ripe_mask(rgb: np.ndarray, bunch: np.ndarray, p: HSVParams) -> np.ndarray:
    """Section 3.3: hueMask & saturationMask & valueMask inside the bunch."""
    hsv = color.rgb2hsv(rgb)  # same ranges as MATLAB rgb2hsv: [0, 1]
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    if p.h_low <= p.h_high:
        hm = (h >= p.h_low) & (h <= p.h_high)
    else:  # wraps round through red
        hm = (h >= p.h_low) | (h <= p.h_high)
    sm = (s >= p.s_low) & (s <= p.s_high)
    vm = (v >= p.v_low) & (v <= p.v_high)
    return hm & sm & vm & bunch


def ripe_percentage(ripe: np.ndarray, bunch: np.ndarray) -> float:
    """
    Section 3.3 code: sum regionprops areas of the ripe regions, divide by
    the area of the filled whole-bunch image, times 100.
    (Summing region areas equals counting ripe pixels.)
    """
    regions = measure.regionprops(measure.label(ripe))
    ripe_area = sum(r.area for r in regions)
    total = int(bunch.sum())
    return 100.0 * ripe_area / total if total else 0.0


def photo_warnings(rgb: np.ndarray, bunch: np.ndarray) -> list[str]:
    """
    Plain-language reasons to look at a photo by hand. The method assumes one
    bunch on a plain background (Wang et al., 2024, Section 3.1); these flag
    photos that break that assumption. They never change the grade.
    """
    notes = []
    top, bottom, left, right = content_box(rgb)
    if (top, bottom, left, right) != (0, rgb.shape[0], 0, rgb.shape[1]):
        notes.append("black or white bars at the edges were ignored")
    if edge_share(bunch[top:bottom, left:right]) > 0.25:
        notes.append("the bunch area touches the photo edge a lot: the photo may "
                     "show several bunches or a lot of ground")
    if bunch.mean() > 0.85:
        notes.append("almost the whole photo was taken as the bunch: the background "
                     "could not be separated")
    return notes


def classify(percent: float, p: HSVParams) -> str:
    """Table 1."""
    if percent <= p.unripe_max:
        return "unripe"
    if percent <= p.underripe_max:
        return "under ripe"
    if percent <= p.ripe_max:
        return "ripe"
    return "over ripe"


# --------------------------------------------------------------------------- #
# One image / one bunch
# --------------------------------------------------------------------------- #
@dataclass
class SideResult:
    image: str
    bunch_area_px: int
    ripe_area_px: int
    ripe_percent: float
    warnings: list = field(default_factory=list)


@dataclass
class BunchResult:
    sides: list = field(default_factory=list)
    average_percent: float = 0.0
    category: str = ""


def analyse_image(rgb: np.ndarray, p: HSVParams,
                  fruit_mask: np.ndarray | None = None):
    """
    Run steps 1-4 on one photo. Pass `fruit_mask` (bool array, same H x W)
    to skip background removal, e.g. a YOLOv8 segmentation mask for Test B.
    """
    bunch = fruit_mask.astype(bool) if fruit_mask is not None else extract_bunch_mask(rgb, p)
    rm = ripe_mask(rgb, bunch, p)
    return bunch, rm, ripe_percentage(rm, bunch)


def grade_bunch(paths: list[str], p: HSVParams, masks: list | None = None,
                save_dir: str | None = None) -> BunchResult:
    """Steps 1-6 for one bunch (front and back photos, or just one)."""
    res = BunchResult()
    for i, path in enumerate(paths):
        rgb = fit_long_edge(load_rgb(path), p.max_size)
        fm = None
        if masks and masks[i]:
            fm = load_mask(masks[i], rgb.shape[:2])
        bunch, rm, pct = analyse_image(rgb, p, fm)
        res.sides.append(SideResult(os.path.basename(path), int(bunch.sum()),
                                    int(rm.sum()), round(pct, 2),
                                    [] if fm is not None else photo_warnings(rgb, bunch)))
        if save_dir:
            save_panel(rgb, bunch, rm, pct, path, save_dir)
    res.average_percent = round(float(np.mean([s.ripe_percent for s in res.sides])), 2)
    res.category = classify(res.average_percent, p)
    return res


def save_panel(rgb, bunch, rm, pct, src, save_dir):
    """Save original | extracted bunch (black bg, Fig. 5) | ripe region."""
    os.makedirs(save_dir, exist_ok=True)
    extracted = rgb * bunch[..., None]
    ripe_only = rgb * rm[..., None]
    panel = np.concatenate([rgb, extracted, ripe_only], axis=1)
    name = os.path.splitext(os.path.basename(src))[0]
    Image.fromarray((panel * 255).astype(np.uint8)).save(
        os.path.join(save_dir, f"{name}_panel_{pct:.1f}pct.jpg"), quality=90)


# --------------------------------------------------------------------------- #
# Evaluation (what Section 7 of the proposal asks for)
# --------------------------------------------------------------------------- #
def evaluate(y_true: list[str], y_pred: list[str]) -> dict:
    idx = {c: i for i, c in enumerate(CATEGORIES)}
    cm = np.zeros((4, 4), dtype=int)
    for t, pr in zip(y_true, y_pred):
        cm[idx[t], idx[pr]] += 1
    per_class = {}
    for c, i in idx.items():
        tp = cm[i, i]
        prec = tp / cm[:, i].sum() if cm[:, i].sum() else float("nan")
        rec = tp / cm[i, :].sum() if cm[i, :].sum() else float("nan")
        per_class[c] = {"precision": round(float(prec), 3),
                        "recall": round(float(rec), 3),
                        "support": int(cm[i, :].sum())}
    return {"accuracy": round(float(np.trace(cm) / cm.sum()), 4),
            "n": int(cm.sum()),
            "confusion_matrix": {"rows=true, cols=predicted": CATEGORIES,
                                 "matrix": cm.tolist()},
            "per_class": per_class}


def normalise_label(s: str) -> str:
    s = s.strip().lower().replace("-", " ").replace("_", " ")
    s = {"underripe": "under ripe", "overripe": "over ripe"}.get(s, s)
    if s not in CATEGORIES:
        raise ValueError(f"Unknown label '{s}'. Use one of {CATEGORIES}.")
    return s


def run_batch(csv_path: str, p: HSVParams, out_dir: str, panels: bool):
    """
    CSV columns: id, front, back, label   (back may be empty; label optional)
    Optional columns: front_mask, back_mask  (for Test B with YOLO masks)
    Paths are relative to the CSV's folder.
    """
    base = os.path.dirname(os.path.abspath(csv_path))
    os.makedirs(out_dir, exist_ok=True)
    rows_out, y_true, y_pred = [], [], []
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            paths = [os.path.join(base, row["front"])]
            masks = [row.get("front_mask") and os.path.join(base, row["front_mask"])]
            if row.get("back"):
                paths.append(os.path.join(base, row["back"]))
                masks.append(row.get("back_mask") and os.path.join(base, row["back_mask"]))
            r = grade_bunch(paths, p, masks, out_dir if panels else None)
            label = normalise_label(row["label"]) if row.get("label") else ""
            front = r.sides[0].ripe_percent
            back = r.sides[1].ripe_percent if len(r.sides) > 1 else ""
            rows_out.append({"id": row["id"], "front_pct": front, "back_pct": back,
                             "average_pct": r.average_percent,
                             "predicted": r.category, "manual": label,
                             "status": ("OK" if label == r.category else "Misclassified") if label else "",
                             "check": "; ".join(w for s in r.sides for w in s.warnings)})
            if label:
                y_true.append(label)
                y_pred.append(r.category)
            print(f"{row['id']:>6}  {r.average_percent:6.2f}%  {r.category:<11} {label}")

    with open(os.path.join(out_dir, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)
    summary = {"params": asdict(p)}
    if y_true:
        summary["evaluation"] = evaluate(y_true, y_pred)
        print(f"\nAccuracy: {summary['evaluation']['accuracy']*100:.1f}% "
              f"on {summary['evaluation']['n']} bunches")
    with open(os.path.join(out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(f"Wrote {out_dir}/results.csv and summary.json")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main():
    # `run` and `calibrate` are the automated, plain-language entry points;
    # they live in calibrate.py so this file stays the method itself.
    import sys
    if len(sys.argv) > 1 and sys.argv[1] in ("run", "calibrate"):
        import calibrate
        calibrate.main(sys.argv[1:])
        return

    ap = argparse.ArgumentParser(
        description="Wang et al. (2024) HSV ripeness baseline",
        epilog="Automated use: 'python hsv_baseline.py run --data FOLDER' calibrates "
               "on 30 bunches, tests on the rest and writes a plain-language report. "
               "See 'python hsv_baseline.py run --help'.")
    ap.add_argument("images", nargs="*", help="front [back] photo of ONE bunch")
    ap.add_argument("--batch", help="CSV: id,front,back,label[,front_mask,back_mask]")
    ap.add_argument("--mask", nargs="*", help="bunch mask(s) for the given images (skips background removal)")
    ap.add_argument("--out", default="hsv_output", help="output folder")
    ap.add_argument("--panels", action="store_true", help="save visual panels")
    ap.add_argument("--s-low", type=float, default=0.68)
    ap.add_argument("--s-high", type=float, default=1.0)
    ap.add_argument("--h-range", type=float, nargs=2, default=[0.0, 1.0])
    ap.add_argument("--v-range", type=float, nargs=2, default=[0.0, 1.0])
    ap.add_argument("--max-size", type=int, default=0, metavar="PX",
                    help="shrink each photo's long edge to PX before processing "
                         "(0 = native size). Use on mixed-resolution sets: the "
                         "structuring element is a fraction of the image, so "
                         "multi-megapixel photos are ~100x slower.")
    ap.add_argument("--settings", metavar="FILE",
                    help="use a settings file made by 'calibrate' or 'run' "
                         "(overrides the threshold options above)")
    a = ap.parse_args()

    if a.settings:
        from baseline_settings import load_settings
        p = load_settings(a.settings)
        if a.max_size:
            p.max_size = a.max_size
    else:
        p = HSVParams(s_low=a.s_low, s_high=a.s_high,
                      h_low=a.h_range[0], h_high=a.h_range[1],
                      v_low=a.v_range[0], v_high=a.v_range[1],
                      max_size=a.max_size)

    if a.batch:
        run_batch(a.batch, p, a.out, a.panels)
    elif a.images:
        r = grade_bunch(a.images, p, a.mask, a.out if a.panels else None)
        print(json.dumps(asdict(r), indent=2))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
