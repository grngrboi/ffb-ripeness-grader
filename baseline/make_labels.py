"""
Build a labels.csv for hsv_baseline.py from a folder-per-class dataset.

    archive/
      Belum Masak/   Belum Masak (1).jpg ...
      Masak/         Masak (1).jpg ...
      Terlalu Masak/ Terlalu Masak (1).jpg ...

Each image is treated as one bunch photographed once, so `back` is left
empty and the bunch average is that single photo's ripe %. If your own
photos come in front/back pairs, use --pair to join them: files whose names
differ only by the two suffixes are merged into one row.

    python make_labels.py archive --out labels.csv
    python make_labels.py archive --out labels.csv --pair _front _back
    python make_labels.py mydata --out labels.csv --map "Ripe=ripe" --map "Raw=unripe"

Folder names are matched case-insensitively. A folder with no mapping is
skipped with a warning, so unlabelled or junk folders cannot silently enter
the evaluation.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys

from hsv_baseline import CATEGORIES, normalise_label

# Malay grade names used by the archive dataset. "Under ripe" (the second of
# the paper's four grades) has no folder here -- see the warning printed at
# the end.
DEFAULT_MAP = {
    "belum masak": "unripe",
    "mentah": "unripe",
    "masak": "ripe",
    "terlalu masak": "over ripe",
    "kurang masak": "under ripe",
    # English folder names, in case the dataset is renamed
    "unripe": "unripe",
    "under ripe": "under ripe",
    "underripe": "under ripe",
    "ripe": "ripe",
    "over ripe": "over ripe",
    "overripe": "over ripe",
}

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


def natural_key(name: str):
    """Sort 'x (2)' before 'x (10)'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def folder_label(folder: str, overrides: dict[str, str]) -> str | None:
    key = folder.strip().lower()
    if key in overrides:
        return normalise_label(overrides[key])
    if key in DEFAULT_MAP:
        return DEFAULT_MAP[key]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", help="dataset folder containing one subfolder per grade")
    ap.add_argument("--out", default="labels.csv", help="CSV to write")
    ap.add_argument("--map", action="append", default=[], metavar="FOLDER=GRADE",
                    help="map a folder name to a grade; repeatable")
    ap.add_argument("--pair", nargs=2, metavar=("FRONT", "BACK"),
                    help="join front/back photos by these filename suffixes")
    ap.add_argument("--limit", type=int,
                    help="keep only the first N images per class (quick trial run)")
    a = ap.parse_args()

    overrides = {}
    for m in a.map:
        if "=" not in m:
            ap.error(f"--map needs FOLDER=GRADE, got {m!r}")
        folder, grade = m.split("=", 1)
        overrides[folder.strip().lower()] = grade.strip()

    root = os.path.abspath(a.root)
    if not os.path.isdir(root):
        ap.error(f"not a folder: {root}")
    csv_path = os.path.abspath(a.out)
    csv_dir = os.path.dirname(csv_path)

    rows, skipped, counts = [], [], {c: 0 for c in CATEGORIES}
    for folder in sorted(os.listdir(root)):
        fdir = os.path.join(root, folder)
        if not os.path.isdir(fdir):
            continue
        label = folder_label(folder, overrides)
        if label is None:
            skipped.append(folder)
            continue

        names = sorted((n for n in os.listdir(fdir)
                        if os.path.splitext(n)[1].lower() in IMAGE_EXT),
                       key=natural_key)

        if a.pair:
            fs, bs = a.pair
            backs = {}
            for n in names:
                stem, ext = os.path.splitext(n)
                if stem.endswith(bs):
                    backs[stem[:-len(bs)] + ext.lower()] = n
            fronts = [n for n in names if os.path.splitext(n)[0].endswith(fs)]
            items = []
            for n in fronts:
                stem, ext = os.path.splitext(n)
                base = stem[:-len(fs)]
                items.append((base, n, backs.get(base + ext.lower(), "")))
            orphans = len(names) - len(fronts) - sum(1 for _, _, b in items if b)
            if orphans:
                print(f"  note: {orphans} file(s) in {folder!r} matched neither "
                      f"{fs!r} nor a front photo", file=sys.stderr)
        else:
            items = [(os.path.splitext(n)[0], n, "") for n in names]

        if a.limit:
            items = items[:a.limit]

        for base, front, back in items:
            rows.append({
                "id": base,
                "front": os.path.relpath(os.path.join(fdir, front), csv_dir).replace("\\", "/"),
                "back": os.path.relpath(os.path.join(fdir, back), csv_dir).replace("\\", "/") if back else "",
                "label": label,
            })
            counts[label] += 1
        print(f"{folder!r} -> {label}: {len(items)} bunches")

    if not rows:
        sys.exit("No images found. Check the folder names and --map.")

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "front", "back", "label"])
        w.writeheader()
        w.writerows(rows)

    print(f"\nWrote {csv_path}  ({len(rows)} bunches)")
    for c in CATEGORIES:
        print(f"  {c:<11} {counts[c]}")
    if skipped:
        print(f"Skipped (no grade mapping): {', '.join(repr(s) for s in skipped)}")
    missing = [c for c in CATEGORIES if counts[c] == 0]
    if missing:
        print(f"\nWARNING: no samples for {', '.join(missing)}. Table 1 can still "
              f"predict that grade, so every such prediction counts as an error "
              f"and its recall is undefined. Say this in the report.")


if __name__ == "__main__":
    main()
