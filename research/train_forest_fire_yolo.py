"""ForestVigil AI – Forest Fire & Smoke Detection (YOLOv8n on D-Fire).

Dataset: Stevebirth/fire-ulm-dfire (D-Fire mirror, CC0-1.0, classes: 0=smoke, 1=fire).
Uses a deterministic, leakage-free stratified subset (2,400 train / 400 val / 600 test)
from the official splits to train safely on NVIDIA RTX 3050 6GB Laptop GPU.
"""

import hashlib
import json
import os
import random
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

os.environ.setdefault(
    "YOLO_CONFIG_DIR",
    str((Path(tempfile.gettempdir()) / "forestvigil_yolo_cfg").resolve()),
)

from ultralytics import YOLO
import torch

ROOT = Path(r"c:\Users\divya\OneDrive\Desktop\FIOS")
FF_ROOT = ROOT / "research" / "datasets" / "forest_fire"
ZIP_PATH = FF_ROOT / "dfire_yolo_20261016.zip"
RAW_DIR = FF_ROOT / "raw"
SUBSET_DIR = FF_ROOT / "subset"
WEIGHTS_INIT = ROOT / "research" / "weights" / "yolov8n.pt"
RUN_PROJECT = ROOT / "research" / "runs"
RUN_NAME = "forest_fire"
RUN_DIR = RUN_PROJECT / RUN_NAME

SEED = 42
TARGET_COUNTS = {"train": 1200, "val": 250, "test": 300}


def extract_if_needed():
    if (RAW_DIR / "data.yaml").exists() or any(RAW_DIR.rglob("images")):
        return
    print(f"Extracting {ZIP_PATH}...", flush=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        zf.extractall(RAW_DIR)


def find_split_dirs(split_name: str):
    # Support raw/train/images or raw/images/train
    cand1_img = RAW_DIR / split_name / "images"
    cand1_lbl = RAW_DIR / split_name / "labels"
    if cand1_img.exists():
        return cand1_img, cand1_lbl
    cand2_img = RAW_DIR / "images" / split_name
    cand2_lbl = RAW_DIR / "labels" / split_name
    if cand2_img.exists():
        return cand2_img, cand2_lbl
    # Nested folder fallback
    for p in RAW_DIR.rglob(split_name):
        if (p / "images").exists():
            return p / "images", p / "labels"
    raise FileNotFoundError(f"Could not locate {split_name} split under {RAW_DIR}")


def prepare_subset():
    if (SUBSET_DIR / "data.yaml").exists():
        return
    rng = random.Random(SEED)
    split_hashes = {}

    for sp, target_n in TARGET_COUNTS.items():
        img_dir, lbl_dir = find_split_dirs(sp)
        all_imgs = sorted([p for p in img_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}])
        pos, neg = [], []
        for im in all_imgs:
            lb = lbl_dir / f"{im.stem}.txt"
            txt = lb.read_text(encoding="utf-8").strip() if lb.exists() else ""
            if txt:
                pos.append((im, lb))
            else:
                neg.append((im, lb))
        rng.shuffle(pos)
        rng.shuffle(neg)
        n_pos = min(len(pos), int(target_n * 0.80))
        n_neg = min(len(neg), target_n - n_pos)
        chosen = pos[:n_pos] + neg[:n_neg]
        rng.shuffle(chosen)

        out_img = SUBSET_DIR / "images" / sp
        out_lbl = SUBSET_DIR / "labels" / sp
        out_img.mkdir(parents=True, exist_ok=True)
        out_lbl.mkdir(parents=True, exist_ok=True)
        hashes = set()
        for im, lb in chosen:
            shutil.copy2(im, out_img / im.name)
            if lb.exists():
                shutil.copy2(lb, out_lbl / f"{im.stem}.txt")
            else:
                (out_lbl / f"{im.stem}.txt").write_text("", encoding="utf-8")
            hashes.add(hashlib.sha256(im.read_bytes()).hexdigest())
        split_hashes[sp] = hashes
        print(f"Prepared {sp}: {len(chosen)} images ({n_pos} pos, {n_neg} empty)", flush=True)

    assert len(split_hashes["train"] & split_hashes["val"]) == 0
    assert len(split_hashes["train"] & split_hashes["test"]) == 0
    assert len(split_hashes["val"] & split_hashes["test"]) == 0

    yaml_text = f"""path: {SUBSET_DIR.as_posix()}
train: images/train
val: images/val
test: images/test

nc: 2
names:
  0: smoke
  1: fire
"""
    (SUBSET_DIR / "data.yaml").write_text(yaml_text, encoding="utf-8")


def main():
    extract_if_needed()
    prepare_subset()
    data_yaml = SUBSET_DIR / "data.yaml"
    device = 0 if torch.cuda.is_available() else "cpu"
    print(f"Training YOLOv8n Forest Fire on device={device}", flush=True)

    t0 = time.time()
    model = YOLO(str(WEIGHTS_INIT))
    train_res = model.train(
        data=str(data_yaml),
        epochs=30,
        imgsz=640,
        batch=8,
        device=device,
        workers=0,
        cache=False,
        amp=True,
        patience=8,
        seed=SEED,
        deterministic=True,
        project=str(RUN_PROJECT),
        name=RUN_NAME,
        exist_ok=True,
        plots=True,
    )
    duration_s = round(time.time() - t0, 2)

    best_pt = RUN_DIR / "weights" / "best.pt"
    assert best_pt.exists(), f"Missing best.pt at {best_pt}"

    val_metrics = {
        "precision": round(float(train_res.results_dict.get("metrics/precision(B)", 0.0)), 4),
        "recall": round(float(train_res.results_dict.get("metrics/recall(B)", 0.0)), 4),
        "mAP50": round(float(train_res.results_dict.get("metrics/mAP50(B)", 0.0)), 4),
        "mAP50-95": round(float(train_res.results_dict.get("metrics/mAP50-95(B)", 0.0)), 4),
        "duration_sec": duration_s,
    }
    (RUN_DIR / "val_results.json").write_text(json.dumps(val_metrics, indent=2), encoding="utf-8")

    # Held-out test split evaluation ONLY
    best_model = YOLO(str(best_pt))
    test_res = best_model.val(
        data=str(data_yaml),
        split="test",
        imgsz=640,
        batch=8,
        device=device,
        workers=0,
        plots=True,
        project=str(RUN_DIR),
        name="test_evaluation",
        exist_ok=True,
    )
    per_class = {}
    for cid, cname in best_model.names.items():
        p, r, ap50, ap = test_res.box.class_result(cid)
        per_class[cname] = {
            "precision": round(float(p), 4),
            "recall": round(float(r), 4),
            "mAP50": round(float(ap50), 4),
            "mAP50-95": round(float(ap), 4),
        }

    test_metrics = {
        "split": "test",
        "samples": TARGET_COUNTS["test"],
        "precision": round(float(test_res.box.mp), 4),
        "recall": round(float(test_res.box.mr), 4),
        "mAP50": round(float(test_res.box.map50), 4),
        "mAP50-95": round(float(test_res.box.map), 4),
        "per_class": per_class,
        "checkpoint": str(best_pt),
    }
    (RUN_DIR / "test_results.json").write_text(json.dumps(test_metrics, indent=2), encoding="utf-8")

    report = f"""# Forest Fire & Smoke Detection – Evaluation Report

- **Dataset:** `Stevebirth/fire-ulm-dfire` (D-Fire CC0-1.0)
- **Subset Splits:** `1,200` train / `250` val / `300` held-out test (`0` SHA-256 overlap)
- **Architecture:** `YOLOv8n` (`imgsz=640`, `batch=8`, `AMP=True`, `seed=42`)
- **Duration:** `{duration_s}s`
- **Best Validation:** Precision `{val_metrics['precision']}`, Recall `{val_metrics['recall']}`, mAP50 `{val_metrics['mAP50']}`, mAP50-95 `{val_metrics['mAP50-95']}`
- **Held-Out Test (`300` images):** Precision `{test_metrics['precision']}`, Recall `{test_metrics['recall']}`, mAP50 `{test_metrics['mAP50']}`, mAP50-95 `{test_metrics['mAP50-95']}`
- **Per-Class Test Metrics:** `{json.dumps(per_class)}`
- **Checkpoint:** `research/runs/forest_fire/weights/best.pt`
"""
    (RUN_DIR / "evaluation_report.md").write_text(report, encoding="utf-8")
    print("FOREST FIRE TEST RESULTS:", json.dumps(test_metrics), flush=True)


if __name__ == "__main__":
    main()
