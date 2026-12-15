"""Export a trained YOLO classification model for the PWA (plug and play).

Writes two files straight into the app's model folder:
    app/public/model/model.onnx   the network, run in the browser by ONNX Runtime Web
    app/public/model/model.json   class names, input size, model name (read by the app)

Usage:
    python export_for_pwa.py runs\\yolo26n_cls\\weights\\best.pt
    python export_for_pwa.py runs\\yolov8n_cls\\weights\\best.pt --label "YOLOv8n-cls"
"""
import argparse, json, shutil
from datetime import date
from pathlib import Path
from ultralytics import YOLO

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("weights", help="path to best.pt")
    ap.add_argument("--app", default=str(Path(__file__).resolve().parent.parent / "app" / "public"))
    ap.add_argument("--imgsz", type=int, default=None, help="default: size used in training")
    ap.add_argument("--label", default=None, help="model name shown in the app")
    a = ap.parse_args()

    model = YOLO(a.weights)
    if model.task != "classify":
        raise SystemExit(f"Expected a classification model, got task={model.task!r}")
    train_args = (getattr(model, "ckpt", None) or {}).get("train_args", {}) or {}
    imgsz = a.imgsz or int(train_args.get("imgsz", 224))
    names = [model.names[i] for i in sorted(model.names)]

    # opset 17 + no dynamic shapes + simplify = runs on ORT Web (wasm and webgpu)
    onnx_path = Path(model.export(format="onnx", imgsz=imgsz, opset=17,
                                  dynamic=False, simplify=True, half=False))

    out = Path(a.app) / "model"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(onnx_path, out / "model.onnx")
    label = a.label or Path(a.weights).resolve().parent.parent.name
    meta = {
        "name": label,
        "task": "classify",
        "imgsz": imgsz,
        "names": names,
        "preprocess": "resize-short-side, center-crop, RGB, /255, NCHW",
        "output": "probabilities (softmax already applied)",
        "exported": date.today().isoformat(),
        "source": str(Path(a.weights).resolve()),
    }
    (out / "model.json").write_text(json.dumps(meta, indent=2))
    print(f"\nPWA model updated -> {out}")
    print(json.dumps(meta, indent=2))
    print("\nNow rebuild the app (cd ../app && npm run build). Installed phones then show the update banner.")

if __name__ == "__main__":
    main()
