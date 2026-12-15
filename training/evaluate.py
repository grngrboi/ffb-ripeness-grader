"""Per-class precision / recall / F1, macro F1 and confusion matrix on a split.

Ultralytics only reports top-1 accuracy for classification; the ADR compares
YOLO26n-cls vs YOLOv8n-cls on macro F1, so use this for both models.

Usage:
    python evaluate.py runs\\yolo26n_cls\\weights\\best.pt
    python evaluate.py runs\\yolov8n_cls\\weights\\best.pt --split val
Writes <run folder>\\eval_<split>.csv (per image) and prints the summary.
"""
import argparse, csv
from pathlib import Path
from ultralytics import YOLO

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("weights")
    ap.add_argument("--data", default="datasets/ffb4")
    ap.add_argument("--split", default="test", choices=["train", "val", "test"])
    ap.add_argument("--imgsz", type=int, default=224)
    a = ap.parse_args()

    model = YOLO(a.weights)
    names = [model.names[i] for i in sorted(model.names)]
    root = Path(a.data) / a.split
    rows, y_true, y_pred = [], [], []
    for ci, cname in enumerate(names):
        for img in sorted((root / cname).iterdir()):
            if img.suffix.lower() not in IMG_EXT:
                continue
            r = model(str(img), imgsz=a.imgsz, verbose=False)[0]
            probs = [float(p) for p in r.probs.data]
            pred = int(r.probs.top1)
            y_true.append(ci); y_pred.append(pred)
            rows.append([img.name, cname, names[pred], f"{probs[pred]:.4f}"] + [f"{p:.4f}" for p in probs])

    k = len(names)
    cm = [[0] * k for _ in range(k)]
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1
    print(f"\n{a.split} split, {len(y_true)} images, model {a.weights}\n")
    print(f"{'class':<12}{'precision':>10}{'recall':>9}{'F1':>8}{'n':>6}")
    f1s = []
    for i, n in enumerate(names):
        tp = cm[i][i]; fp = sum(cm[r][i] for r in range(k)) - tp; fn = sum(cm[i]) - tp
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0.0
        f1s.append(f1)
        print(f"{n:<12}{pr:>10.3f}{rc:>9.3f}{f1:>8.3f}{sum(cm[i]):>6}")
    acc = sum(cm[i][i] for i in range(k)) / max(1, len(y_true))
    print(f"\naccuracy  {acc:.4f}\nmacro F1  {sum(f1s) / k:.4f}\n")
    print("confusion matrix (rows = true, cols = predicted)")
    print(" " * 12 + "".join(f"{n[:10]:>11}" for n in names))
    for i, n in enumerate(names):
        print(f"{n[:11]:<12}" + "".join(f"{v:>11}" for v in cm[i]))

    out = Path(a.weights).resolve().parent.parent / f"eval_{a.split}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image", "true", "pred", "pred_prob"] + [f"p_{n}" for n in names])
        w.writerows(rows)
    print(f"\nper-image results -> {out}")

if __name__ == "__main__":
    main()
