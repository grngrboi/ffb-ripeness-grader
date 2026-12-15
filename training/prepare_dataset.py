"""Turn 1_MAIN_hadeemadadum_4class (Images/<class>/ + train/valid/test.csv) into the
folder layout Ultralytics classification expects:

    <out>/train/<class>/*.jpg
    <out>/val/<class>/*.jpg
    <out>/test/<class>/*.jpg

Uses the dataset's own split CSVs, so the split matches the README (598/170/89).
Files are copied, the original dataset is never changed.

Usage (from 04_Program\\training):
    python prepare_dataset.py --src "..\\..\\05_Datasets\\1_MAIN_hadeemadadum_4class" --out datasets\\ffb4
"""
import argparse, csv, shutil
from pathlib import Path

SPLITS = {"train.csv": "train", "valid.csv": "val", "test.csv": "test"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="1_MAIN_hadeemadadum_4class folder")
    ap.add_argument("--out", default="datasets/ffb4")
    a = ap.parse_args()
    src, out = Path(a.src), Path(a.out)
    counts = {}
    for csv_name, split in SPLITS.items():
        with open(src / csv_name, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                img = src / row["file_path"]
                cls = row["class_name"]
                dst = out / split / cls / img.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    shutil.copy2(img, dst)
                counts[(split, cls)] = counts.get((split, cls), 0) + 1
    classes = sorted({c for _, c in counts})
    print(f"{'split':<6}" + "".join(f"{c:>12}" for c in classes) + f"{'total':>8}")
    for split in ("train", "val", "test"):
        row = [counts.get((split, c), 0) for c in classes]
        print(f"{split:<6}" + "".join(f"{n:>12}" for n in row) + f"{sum(row):>8}")
    print(f"\nDone -> {out.resolve()}")

if __name__ == "__main__":
    main()
