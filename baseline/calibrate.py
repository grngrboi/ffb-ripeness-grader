"""
Automated calibration and test of the HSV baseline, with a plain-language report.

Wang et al. (2024, Section 4) did not invent their saturation threshold: they
set it from 30 sample bunches of their own photos. Using their 0.68 on other
photos copies the number but not the procedure. This file repeats the
procedure on the photos being tested:

  1. split the labelled bunches into a calibration set (30, as in the paper)
     and a test set, by bunch, with a fixed seed;
  2. search the colour thresholds and grade cut-offs on the calibration set;
  3. save them as a plain-language settings file (baseline_settings.py);
  4. grade the test set twice: A1 with the paper's values, A2 with the
     calibrated ones;
  5. write report.md (plain words), results_A1.csv, results_A2.csv and
     summary.json.

    python hsv_baseline.py run --data archive
    python hsv_baseline.py run --data labels.csv --out results_run
    python hsv_baseline.py calibrate --data mydata          # step 1-3 only
    python hsv_baseline.py run --data mydata --settings results_run/baseline_settings.json

The search only chooses values for the method's existing knobs. The steps of
the method are unchanged, so A2 is still the paper's method, calibrated the
paper's way.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import itertools
import json
import os
import random
from dataclasses import asdict, replace

import numpy as np
from skimage import color

from baseline_settings import load_settings, save_settings
from hsv_baseline import (CATEGORIES, HSVParams, classify, evaluate, extract_bunch_mask,
                          fit_long_edge, load_mask, load_rgb, normalise_label,
                          photo_warnings, ripe_mask, ripe_percentage)
from make_labels import DEFAULT_MAP, IMAGE_EXT, natural_key

# The search grid. Hue ranges wrap round through red (see HSVParams); the
# first entry is the paper's "any colour".
HUE_OPTIONS = [(0.0, 1.0), (0.90, 0.05), (0.90, 0.10), (0.90, 0.15), (0.90, 0.20)]
S_OPTIONS = np.round(np.arange(0.20, 0.801, 0.05), 2)
V_OPTIONS = np.array([0.0, 0.1, 0.2, 0.3, 0.4, 0.5])
MAX_CUTOFF_CANDIDATES = 40
PIXELS_PER_PHOTO = 20000


# --------------------------------------------------------------------------- #
# Reading a dataset
# --------------------------------------------------------------------------- #
def scan_folder(root: str) -> list[dict]:
    """
    A dataset laid out as one subfolder per grade -> one row per photo.
    Same folder-name rules as make_labels.py. Folders whose name is not a
    known grade are ignored.
    """
    rows = []
    for folder in sorted(os.listdir(root)):
        fdir = os.path.join(root, folder)
        if not os.path.isdir(fdir):
            continue
        label = DEFAULT_MAP.get(folder.strip().lower())
        if label is None:
            continue
        names = sorted((n for n in os.listdir(fdir)
                        if os.path.splitext(n)[1].lower() in IMAGE_EXT),
                       key=natural_key)
        for n in names:
            rows.append({"id": os.path.splitext(n)[0],
                         "front": os.path.join(fdir, n), "back": "",
                         "front_mask": "", "back_mask": "", "label": label})
    return rows


def read_csv_rows(csv_path: str) -> list[dict]:
    """A labels.csv -> the same row shape, with paths made absolute."""
    base = os.path.dirname(os.path.abspath(csv_path))
    rows = []
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            def full(key):
                v = (row.get(key) or "").strip()
                return os.path.join(base, v) if v else ""
            rows.append({"id": row.get("id") or os.path.basename(row["front"]),
                         "front": full("front"), "back": full("back"),
                         "front_mask": full("front_mask"),
                         "back_mask": full("back_mask"),
                         "label": normalise_label(row["label"]) if row.get("label") else ""})
    return rows


def photo_rows(paths: list[str]) -> list[dict]:
    """
    Photos picked one by one -> one row per photo (one bunch, one side).
    The grade comes from the photo's folder name when that folder is a known
    grade (e.g. 'Masak'), so photos picked from a graded dataset keep their
    grade; otherwise the row has no grade and is only graded, not scored.
    """
    rows, seen = [], set()
    for path in sorted(paths, key=lambda p: natural_key(os.path.basename(p))):
        folder = os.path.basename(os.path.dirname(path))
        name = os.path.splitext(os.path.basename(path))[0]
        rid = name if name not in seen else f"{folder}/{name}"
        seen.add(rid)
        rows.append({"id": rid, "front": path, "back": "", "front_mask": "",
                     "back_mask": "", "label": DEFAULT_MAP.get(folder.strip().lower(), "")})
    return rows


def read_rows(src) -> list[dict]:
    """A folder with one subfolder per grade, a labels.csv, or a list of rows."""
    if isinstance(src, list):
        return src
    return scan_folder(src) if os.path.isdir(src) else read_csv_rows(src)


def sides_of(row: dict) -> list[tuple[str, str | None]]:
    """[(photo, mask or None), ...] for the front and, if given, the back."""
    out = [(row["front"], row.get("front_mask") or None)]
    if row.get("back"):
        out.append((row["back"], row.get("back_mask") or None))
    return out


def split_rows(rows: list[dict], n_calib: int, seed: int,
               exclude: set | None = None) -> tuple[list[dict], list[dict]]:
    """
    Calibration and test sets, by bunch (one row = one bunch), with the
    calibration bunches spread evenly over the grades present.
    """
    rows = [r for r in rows if r["label"]]
    if exclude:
        return [r for r in rows if r["id"] in exclude], [r for r in rows if r["id"] not in exclude]
    rng = random.Random(seed)
    by_grade = {c: [r for r in rows if r["label"] == c] for c in CATEGORIES}
    present = [c for c in CATEGORIES if by_grade[c]]
    for c in present:
        rng.shuffle(by_grade[c])
    # An even share per grade, never more than half of a grade's bunches,
    # so every grade keeps bunches for testing.
    calib = []
    for k, c in enumerate(present):
        quota = n_calib // len(present) + (k < n_calib % len(present))
        calib += by_grade[c][:min(quota, len(by_grade[c]) // 2)]
    ids = {r["id"] for r in calib}
    return calib, [r for r in rows if r["id"] not in ids]


# --------------------------------------------------------------------------- #
# Calibration search
# --------------------------------------------------------------------------- #
def photo_hsv_sample(path: str, mask_path: str | None, p: HSVParams,
                     rng: np.random.Generator) -> np.ndarray:
    """The HSV values of up to PIXELS_PER_PHOTO pixels inside the bunch."""
    rgb = fit_long_edge(load_rgb(path), p.max_size)
    bunch = load_mask(mask_path, rgb.shape[:2]) if mask_path else extract_bunch_mask(rgb, p)
    hsv = color.rgb2hsv(rgb)[bunch]
    if len(hsv) > PIXELS_PER_PHOTO:
        hsv = hsv[rng.choice(len(hsv), PIXELS_PER_PHOTO, replace=False)]
    return hsv


def ripe_share_table(hsv: np.ndarray) -> np.ndarray:
    """
    Ripe-area % of one photo for every point of the search grid, shape
    (hue options, saturation options, brightness options). A 2-D histogram
    plus reversed cumulative sums counts "s >= a and v >= b" for all a, b at
    once.
    """
    h, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    s_edges = np.append(S_OPTIONS, 1.0001)
    v_edges = np.append(V_OPTIONS, 1.0001)
    out = np.zeros((len(HUE_OPTIONS), len(S_OPTIONS), len(V_OPTIONS)))
    for k, (lo, hi) in enumerate(HUE_OPTIONS):
        hm = (h >= lo) & (h <= hi) if lo <= hi else (h >= lo) | (h <= hi)
        hist, _, _ = np.histogram2d(s[hm], v[hm], bins=[s_edges, v_edges])
        counts = hist[::-1, ::-1].cumsum(0).cumsum(1)[::-1, ::-1]
        out[k] = 100.0 * counts / max(len(h), 1)
    return out


def best_cutoffs(x: np.ndarray, yi: np.ndarray, n_grades: int):
    """
    The grade cut-offs that best separate the calibration bunches.

    Score = balanced accuracy (the average of each grade's hit rate), so a
    grade with few bunches still counts; ties go to plain accuracy.
    Returns (score, accuracy, cut-offs).
    """
    xs = np.unique(x)
    mids = (xs[:-1] + xs[1:]) / 2 if len(xs) > 1 else xs
    if len(mids) > MAX_CUTOFF_CANDIDATES:
        mids = np.unique(np.quantile(mids, np.linspace(0, 1, MAX_CUTOFF_CANDIDATES)))
    k = n_grades - 1
    if k == 0:
        return 1.0, 1.0, np.array([])
    combos = np.array(list(itertools.combinations(mids, k))) if len(mids) >= k \
        else np.array([np.repeat(mids[:1], k)])
    pred = (x[None, :, None] > combos[:, None, :]).sum(-1)
    correct = pred == yi[None, :]
    recalls = np.stack([correct[:, yi == g].mean(1) for g in range(n_grades)], 1)
    bal, acc = recalls.mean(1), correct.mean(1)
    i = int(np.argmax(bal + 1e-3 * acc))
    return float(bal[i]), float(acc[i]), combos[i]


def cutoffs_to_params(cuts: np.ndarray, present: list[str]) -> tuple[float, float, float]:
    """
    Cut-offs between the grades present -> Table 1's three upper limits.
    A missing grade gets a zero-width band, so it is never given.
    """
    bounds = []
    for j in range(3):
        n_before = sum(c in present for c in CATEGORIES[: j + 1])
        if n_before == 0:
            bounds.append(-1.0)
        elif n_before - 1 < len(cuts):
            bounds.append(round(float(cuts[n_before - 1]), 2))
        else:
            bounds.append(100.0)
    return tuple(bounds)


def calibrate(rows: list[dict], base: HSVParams, seed: int = 0,
              progress=None, cancel=None) -> tuple[HSVParams, dict]:
    """Search the thresholds on `rows` (the calibration bunches)."""
    rng = np.random.default_rng(seed)
    present = [c for c in CATEGORIES if any(r["label"] == c for r in rows)]
    tables, labels, skipped = [], [], []
    for i, row in enumerate(rows, 1):
        if cancel and cancel():
            raise RuntimeError("Stopped.")
        if progress:
            progress(f"Calibrating: bunch {i} of {len(rows)}", i, len(rows))
        try:
            per_side = [ripe_share_table(photo_hsv_sample(f, m, base, rng))
                        for f, m in sides_of(row)]
        except ValueError as exc:
            skipped.append(f"{row['id']}: {exc}")
            continue
        tables.append(np.mean(per_side, axis=0))
        labels.append(present.index(row["label"]))
    if len(set(labels)) < 2:
        raise ValueError("Calibration needs photos of at least two grades.")
    tables, yi = np.array(tables), np.array(labels)

    best = None
    for a, b, c in itertools.product(range(len(HUE_OPTIONS)), range(len(S_OPTIONS)),
                                     range(len(V_OPTIONS))):
        score, acc, cuts = best_cutoffs(tables[:, a, b, c], yi, len(present))
        if best is None or score + 1e-3 * acc > best[0] + 1e-3 * best[1]:
            best = (score, acc, cuts, a, b, c)
    score, acc, cuts, a, b, c = best
    unripe_max, underripe_max, ripe_max = cutoffs_to_params(cuts, present)
    p = replace(base, h_low=HUE_OPTIONS[a][0], h_high=HUE_OPTIONS[a][1],
                s_low=float(S_OPTIONS[b]), s_high=1.0,
                v_low=float(V_OPTIONS[c]), v_high=1.0,
                unripe_max=unripe_max, underripe_max=underripe_max, ripe_max=ripe_max)
    info = {"bunches_used": len(tables),
            "grades_present": present,
            "grades_missing": [g for g in CATEGORIES if g not in present],
            "accuracy_on_calibration_bunches": round(acc, 3),
            "balanced_accuracy_on_calibration_bunches": round(score, 3),
            "skipped": skipped,
            "bunch_ids": [r["id"] for r in rows]}
    return p, info


# --------------------------------------------------------------------------- #
# Testing
# --------------------------------------------------------------------------- #
def test(rows: list[dict], configs: dict[str, HSVParams], progress=None, cancel=None):
    """
    Grade every test bunch with every configuration. The bunch is found once
    per photo (all configurations share the background-removal settings) and
    only the colour step is repeated.
    """
    base = next(iter(configs.values()))
    results = {name: [] for name in configs}
    for i, row in enumerate(rows, 1):
        if cancel and cancel():
            break
        if progress:
            progress(f"Testing: bunch {i} of {len(rows)}", i, len(rows))
        pcts = {name: [] for name in configs}
        notes = []
        try:
            for path, mask_path in sides_of(row):
                rgb = fit_long_edge(load_rgb(path), base.max_size)
                if mask_path:
                    bunch = load_mask(mask_path, rgb.shape[:2])
                else:
                    bunch = extract_bunch_mask(rgb, base)
                    notes += photo_warnings(rgb, bunch)
                for name, p in configs.items():
                    pcts[name].append(ripe_percentage(ripe_mask(rgb, bunch, p), bunch))
        except ValueError as exc:
            notes.append(f"skipped: {exc}")
            pcts = None
        for name, p in configs.items():
            if pcts is None:
                continue
            avg = round(float(np.mean(pcts[name])), 2)
            pred = classify(avg, p)
            results[name].append({"id": row["id"], "average_pct": avg,
                                  "predicted": pred, "manual": row["label"],
                                  "status": "OK" if pred == row["label"] else "Misclassified",
                                  "check": "; ".join(dict.fromkeys(notes))})
    return results


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
GRADE_NAME = {"unripe": "unripe", "under ripe": "under-ripe",
              "ripe": "ripe", "over ripe": "overripe"}


def _pct(x) -> str:
    return "—" if x != x else f"{x * 100:.0f}%"


def write_report(path: str, src: str, n_calib_rows: int, calib_info: dict | None,
                 configs: dict[str, HSVParams], evals: dict, results: dict):
    paper, used = configs["A1"], configs.get("A2")
    L = ["# Colour (HSV) baseline: test report", "",
         f"Made {dt.datetime.now():%d %B %Y, %H:%M} from `{src}`.", ""]

    L += ["## In short", ""]
    for name, title in [("A1", "With the paper's original settings"),
                        ("A2", "With settings calibrated on your photos")]:
        ev = evals.get(name)
        if ev:
            right = int(round(ev["accuracy"] * ev["n"]))
            L.append(f"- **{title} (Test {name}):** {right} of {ev['n']} test bunches "
                     f"graded the same as the label ({ev['accuracy'] * 100:.1f}%).")
    L += ["", "Wang et al. (2024) report 85–86% on their own 50 bunches.", ""]

    L += ["## How this test was done", "",
          f"1. The labelled bunches were split into {n_calib_rows} calibration bunches and "
          f"{evals['A1']['n'] if 'A1' in evals else 0} test bunches. A bunch is never in both.",
          "2. The paper set its colour threshold from 30 sample bunches (Section 4). "
          "The same was done here: the program tried every combination of colour "
          "settings and grade cut-offs on the calibration bunches and kept the best.",
          "3. The test bunches were then graded twice, once with the paper's settings (A1) "
          "and once with the calibrated settings (A2). Only test bunches count in the scores.",
          ""]

    if calib_info:
        missing = calib_info["grades_missing"]
        L += ["## Calibration", "",
              f"- Bunches used: {calib_info['bunches_used']}",
              f"- Grades present: {', '.join(GRADE_NAME[g] for g in calib_info['grades_present'])}",
              f"- Score on the calibration bunches themselves: "
              f"{calib_info['accuracy_on_calibration_bunches'] * 100:.0f}%. Expect the test "
              f"score to be lower; the test bunches were not seen during calibration."]
        if missing:
            L.append(f"- **No photos of: {', '.join(GRADE_NAME[g] for g in missing)}.** "
                     "The calibrated settings never give that grade.")
        if calib_info["skipped"]:
            L.append(f"- Skipped (no bunch found): {len(calib_info['skipped'])}")
        L.append("")

    L += ["## Settings: the paper's against the ones used", "",
          "| Setting | What it means | Paper (A1) |" + (" Calibrated (A2) |" if used else ""),
          "|---|---|---|" + ("---|" if used else "")]

    def hue(p):
        if (p.h_low, p.h_high) == (0.0, 1.0):
            return "any colour"
        return f"{p.h_low:.2f} → red → {p.h_high:.2f}" if p.h_low > p.h_high \
            else f"{p.h_low:.2f}–{p.h_high:.2f}"

    rows = [("Which colours count", "0 = red, 0.08 = orange, 0.17 = yellow", hue),
            ("How strong the colour must be", "0 = grey, 1 = vivid", lambda p: f"{p.s_low:.2f} or more"),
            ("How bright it must be", "0 = black, 1 = white", lambda p: f"{p.v_low:.2f} or more"),
            ("Unripe up to", "% of the bunch ripe-coloured", lambda p: f"{p.unripe_max:g}%"),
            ("Under-ripe up to", "", lambda p: f"{p.underripe_max:g}%"),
            ("Ripe up to (above = overripe)", "", lambda p: f"{p.ripe_max:g}%")]
    for name, meaning, f in rows:
        L.append(f"| {name} | {meaning} | {f(paper)} |" + (f" {f(used)} |" if used else ""))
    L += ["", "Why calibrate: the paper's 0.68 colour-strength threshold was tuned on the "
          "paper's own photos, camera and lighting. Copying the number to other photos does "
          "not copy how it was found.", ""]

    L += ["## Grade by grade (test bunches)", "",
          "How many bunches of each grade the program found (its hit rate).", "",
          "| Grade | Test bunches | Paper (A1) |" + (" Calibrated (A2) |" if used else ""),
          "|---|---|---|" + ("---|" if used else "")]
    for g in CATEGORIES:
        n = evals["A1"]["per_class"][g]["support"]
        if not n:
            continue
        L.append(f"| {GRADE_NAME[g]} | {n} | {_pct(evals['A1']['per_class'][g]['recall'])} |"
                 + (f" {_pct(evals['A2']['per_class'][g]['recall'])} |" if used else ""))
    L.append("")

    bars = "black or white bars at the edges were ignored"
    n_bars = sum(bars in r["check"] for r in results["A1"])
    flagged = [r for r in results["A1"] if r["check"].replace(bars, "").strip("; ")]
    if flagged or n_bars:
        L += ["## Photos worth a look", ""]
        if n_bars:
            L += [f"{n_bars} test photos had black or white bars at the edges. "
                  "The bars were cut off before looking for the bunch.", ""]
        if flagged:
            L += [f"{len(flagged)} test photos break the method's assumption of one bunch "
                  "on a plain background. Their grades still count. The first few:", ""]
            for r in flagged[:15]:
                L.append(f"- `{r['id']}`: {r['check'].replace(bars, '').strip('; ')}")
        L.append("")

    L += ["## Files", "",
          "- `baseline_settings.json`: the calibrated settings, in plain words",
          "- `results_A1.csv`, `results_A2.csv`: one row per test bunch",
          "- `summary.json`: the exact numbers for the report (confusion matrices, "
          "precision and recall)", ""]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))


# --------------------------------------------------------------------------- #
# The whole run
# --------------------------------------------------------------------------- #
def run(src: str, out: str, n_calib: int = 30, seed: int = 0, max_size: int = 1024,
        settings: str | None = None, calibrate_only: bool = False,
        progress=None, cancel=None) -> dict:
    """Calibrate (or load settings), test, and write everything to `out`."""
    os.makedirs(out, exist_ok=True)
    rows = read_rows(src)
    if isinstance(src, list):
        src = f"{len(rows)} chosen photos"
    if not any(r["label"] for r in rows):
        raise ValueError("No graded photos found. Use a folder with one subfolder per "
                         "grade, or a labels.csv with a 'label' column.")
    paper = HSVParams(max_size=max_size)

    if settings:
        used = load_settings(settings)
        with open(settings, encoding="utf-8") as f:
            calib_info = json.load(f).get("calibration")
        exclude = set((calib_info or {}).get("bunch_ids", []))
        calib_rows, test_rows = split_rows(rows, 0, seed, exclude=exclude)
        paper = replace(paper, max_size=used.max_size)
    else:
        calib_rows, test_rows = split_rows(rows, n_calib, seed)
        used, calib_info = calibrate(calib_rows, paper, seed, progress, cancel)
        save_settings(os.path.join(out, "baseline_settings.json"), used,
                      about=(f"Settings for the colour (HSV) baseline. Made automatically "
                             f"from {len(calib_rows)} calibration bunches of '{src}' on "
                             f"{dt.date.today():%d %B %Y} (seed {seed})."),
                      calibration=calib_info)
    if calibrate_only:
        return {"settings": used, "calibration": calib_info}
    if not test_rows:
        raise ValueError("No bunches left to test after calibration.")

    configs = {"A1": paper, "A2": used}
    results = test(test_rows, configs, progress, cancel)
    evals = {}
    for name, recs in results.items():
        if recs:
            evals[name] = evaluate([r["manual"] for r in recs], [r["predicted"] for r in recs])
        with open(os.path.join(out, f"results_{name}.csv"), "w", newline="",
                  encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id", "average_pct", "predicted",
                                              "manual", "status", "check"])
            w.writeheader()
            w.writerows(recs)
    summary = {"source": src, "seed": seed,
               "tests": {"A1": "paper's settings", "A2": "calibrated settings"},
               "params": {k: asdict(v) for k, v in configs.items()},
               "calibration": calib_info, "evaluation": evals}
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    write_report(os.path.join(out, "report.md"), src, len(calib_rows), calib_info,
                 configs, evals, results)
    return {"settings": used, "calibration": calib_info, "evaluation": evals,
            "results": results, "out": out}


def main(argv: list[str]):
    cmd, rest = argv[0], argv[1:]
    ap = argparse.ArgumentParser(
        prog=f"hsv_baseline.py {cmd}",
        description=("Calibrate the colour baseline on your photos, test it, and write a "
                     "plain-language report." if cmd == "run" else
                     "Only calibrate: find the settings and save baseline_settings.json."))
    ap.add_argument("--data", required=True,
                    help="a folder with one subfolder per grade, or a labels.csv")
    ap.add_argument("--out", default="results_run", help="where to put the results")
    ap.add_argument("--calib", type=int, default=30,
                    help="how many bunches to calibrate on (the paper used 30)")
    ap.add_argument("--seed", type=int, default=0,
                    help="change to get a different random split")
    ap.add_argument("--size", type=int, default=1024, metavar="PX",
                    help="shrink photos so the long edge is PX first (0 = full size, slow)")
    if cmd == "run":
        ap.add_argument("--settings", metavar="FILE",
                        help="skip calibration and use this settings file; its "
                             "calibration bunches are left out of the test")
    a = ap.parse_args(rest)

    def show(msg, i, n):
        if i == n or i % 25 == 0:
            print(msg)

    r = run(a.data, a.out, a.calib, a.seed, a.size,
            settings=getattr(a, "settings", None), calibrate_only=(cmd == "calibrate"),
            progress=show)
    print(f"\nSettings saved: {os.path.join(a.out, 'baseline_settings.json')}")
    if cmd == "run":
        for name in ("A1", "A2"):
            ev = r["evaluation"].get(name)
            if ev:
                print(f"Test {name}: {ev['accuracy'] * 100:.1f}% of {ev['n']} test bunches")
        print(f"Report: {os.path.join(a.out, 'report.md')}")
