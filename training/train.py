"""Train a YOLO classification model on the prepared 4-class FFB dataset.

Examples:
    python train.py                                  # YOLO26n-cls (main model)
    python train.py --model yolov8n-cls.pt --name yolov8n_cls   # backup model
    python train.py --device 0                       # use NVIDIA GPU 0
"""
import argparse
from pathlib import Path
from ultralytics import YOLO

RUNS = Path(__file__).resolve().parent / "runs"  # absolute, so results land in training\runs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="yolo26n-cls.pt")
    ap.add_argument("--data", default="datasets/ffb4")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=224)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--device", default="cpu", help="'cpu' or GPU index like 0")
    ap.add_argument("--name", default="yolo26n_cls")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()

    model = YOLO(a.model)  # downloads ImageNet-pretrained weights the first time
    model.train(
        data=a.data, epochs=a.epochs, imgsz=a.imgsz, batch=a.batch,
        device=a.device, workers=a.workers, patience=20, seed=0,
        project=str(RUNS), name=a.name, exist_ok=False,
    )
    # Final scores on the held-out test split (never seen in training)
    best = YOLO(str(model.trainer.best))
    m = best.val(data=a.data, split="test", imgsz=a.imgsz, device=a.device,
                 project=str(RUNS), name=f"{a.name}_test")
    print(f"\nTEST top-1 accuracy: {m.top1:.4f}")
    print(f"Weights: {model.trainer.best}")

if __name__ == "__main__":
    main()
