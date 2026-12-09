"""ForestVigil AI – Expanded 589-Image Wildlife YOLOv8n Training Script.

Important scope notes:
- Initializes strictly from the official pretrained checkpoint `research/weights/yolov8n.pt`
  (NOT from `research/runs/wildlife_baseline/weights/best.pt` or `wildlife_expanded_260/weights/best.pt`).
- Uses `research/datasets/expanded_600/data.yaml` (589 verified strict-Asian camera-trap images:
  412 train / 87 val / 90 test across 5 wildlife classes plus 50 sequence-pure empty background frames).
- Training uses ONLY `train` and `val` splits; the 90-image held-out `test` split is untouched.
- Records system RAM, commit headroom, and GPU VRAM telemetry every epoch and safe-stops on low memory.
"""

import argparse
import ctypes
import json
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault(
    "YOLO_CONFIG_DIR",
    r"C:\Users\divya\.gemini\antigravity\brain\00f10e88-e416-47fa-8f06-3ef7fdd0cd17\scratch\ultralytics_cfg",
)

import torch
from ultralytics import YOLO
from ultralytics.utils import YAML

RESEARCH_DIR = Path(__file__).resolve().parent
DATA_YAML = RESEARCH_DIR / "datasets" / "expanded_600" / "data.yaml"
AUDIT_MD = RESEARCH_DIR / "datasets" / "expanded_600" / "expanded_600_audit.md"
OFFICIAL_WEIGHTS = RESEARCH_DIR / "weights" / "yolov8n.pt"
RUNS_PROJECT = RESEARCH_DIR / "runs"
RUN_NAME = "wildlife_expanded_600"

EXPECTED_NAMES = {
    0: "deer",
    1: "wild_boar",
    2: "asian_elephant",
    3: "leopard",
    4: "tiger",
}
EXPECTED_SPLITS = {"train": 412, "val": 87, "test": 90}


def get_system_resources() -> dict:
    """Return current disk, system RAM, commit memory, and CUDA GPU VRAM headroom."""
    disk = shutil.disk_usage(RESEARCH_DIR)

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    mem = MemoryStatus()
    mem.dwLength = ctypes.sizeof(MemoryStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))

    cuda_ok = torch.cuda.is_available()
    vram_free_mb = 0.0
    vram_total_mb = 0.0
    gpu_name = "None"
    if cuda_ok:
        free_b, total_b = torch.cuda.mem_get_info(0)
        vram_free_mb = free_b / (1024 ** 2)
        vram_total_mb = total_b / (1024 ** 2)
        gpu_name = torch.cuda.get_device_name(0)

    return {
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "ram_total_gb": round(mem.ullTotalPhys / (1024 ** 3), 2),
        "ram_avail_gb": round(mem.ullAvailPhys / (1024 ** 3), 2),
        "ram_load_pct": int(mem.dwMemoryLoad),
        "commit_avail_gb": round(mem.ullAvailPageFile / (1024 ** 3), 2),
        "cuda_available": cuda_ok,
        "gpu_name": gpu_name,
        "vram_free_mb": round(vram_free_mb, 1),
        "vram_total_mb": round(vram_total_mb, 1),
    }


def verify_dataset() -> dict:
    """Verify expanded_600 dataset splits, stems, class mapping, and background label files."""
    if not AUDIT_MD.exists():
        raise FileNotFoundError(f"Audit report missing: {AUDIT_MD}")
    if not DATA_YAML.exists():
        raise FileNotFoundError(f"Dataset YAML missing: {DATA_YAML}")

    cfg = YAML.load(DATA_YAML)
    assert cfg.get("nc") == 5, f"Expected nc=5, got {cfg.get('nc')}"
    names = {int(k): v for k, v in cfg.get("names", {}).items()}
    assert names == EXPECTED_NAMES, f"Class mismatch: {names} vs {EXPECTED_NAMES}"

    base = Path(cfg["path"])
    split_summary = {}
    for sp, expected_n in EXPECTED_SPLITS.items():
        img_dir = base / cfg[sp]
        lbl_dir = base / cfg[sp].replace("images", "labels")
        imgs = sorted(img_dir.glob("*.*"))
        lbls = sorted(lbl_dir.glob("*.txt"))
        assert len(imgs) == expected_n, f"{sp} image count {len(imgs)} != {expected_n}"
        assert len(lbls) == expected_n, f"{sp} label count {len(lbls)} != {expected_n}"
        assert [p.stem for p in imgs] == [p.stem for p in lbls], f"{sp} stem mismatch"
        box_count = 0
        empty_count = 0
        for lp in lbls:
            lines = [ln for ln in lp.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if not lines:
                empty_count += 1
            else:
                box_count += len(lines)
        split_summary[sp] = {
            "images": len(imgs),
            "labels": len(lbls),
            "boxes": box_count,
            "empty_backgrounds": empty_count,
        }

    return {"names": names, "splits": split_summary}


def preflight_check(
    weights_path: Path,
    min_vram_mb: float = 2000.0,
    min_ram_gb: float = 1.0,
    min_commit_gb: float = 2.5,
) -> tuple[dict, dict]:
    """Ensure dataset integrity, official weights, and safe system resource headroom before training."""
    ds_info = verify_dataset()
    res = get_system_resources()

    if not res["cuda_available"]:
        raise RuntimeError("CUDA is not available to PyTorch; aborting GPU training.")
    if res["vram_free_mb"] < min_vram_mb:
        raise RuntimeError(f"Insufficient free GPU VRAM ({res['vram_free_mb']} MB < {min_vram_mb} MB).")
    if res["ram_avail_gb"] < min_ram_gb and res["commit_avail_gb"] < min_commit_gb:
        raise RuntimeError(
            f"Insufficient memory (RAM free={res['ram_avail_gb']} GB, commit free={res['commit_avail_gb']} GB)."
        )
    if res["disk_free_gb"] < 1.5:
        raise RuntimeError(f"Insufficient free disk space ({res['disk_free_gb']} GB < 1.5 GB).")
    if not weights_path.exists():
        raise FileNotFoundError(f"Official YOLOv8n pretrained checkpoint missing: {weights_path}")
    if weights_path.resolve() != OFFICIAL_WEIGHTS.resolve():
        raise ValueError(f"Refusing non-official starting weights: {weights_path}")

    return res, ds_info


def extract_validation_metrics(results, names: dict[int, str]) -> dict:
    """Extract overall and per-class validation metrics from Ultralytics DetMetrics."""
    if results is None or not hasattr(results, "box"):
        return {}

    box = results.box
    per_class = {}
    for cid, cname in names.items():
        idx_list = list(getattr(box, "ap_class_index", []))
        if cid in idx_list:
            pos = idx_list.index(cid)
            p, r, ap50, ap = box.class_result(pos)
            per_class[cname] = {
                "class_id": cid,
                "precision": round(float(p), 4),
                "recall": round(float(r), 4),
                "mAP50": round(float(ap50), 4),
                "mAP50_95": round(float(ap), 4),
            }
        else:
            per_class[cname] = {"class_id": cid, "present_in_val": False}

    return {
        "overall": {
            "precision": round(float(box.mp), 4),
            "recall": round(float(box.mr), 4),
            "mAP50": round(float(box.map50), 4),
            "mAP50_95": round(float(box.map), 4),
        },
        "per_class": per_class,
        "speed_ms": {k: round(float(v), 2) for k, v in getattr(results, "speed", {}).items()},
    }


def train_expanded(weights_path: Path) -> None:
    """Run YOLOv8n training on expanded_600 (train/val only) with per-epoch resource telemetry."""
    res, ds_info = preflight_check(weights_path)
    print("DATASET_VERIFIED:", json.dumps(ds_info), flush=True)
    print("PREFLIGHT_OK:", json.dumps(res), flush=True)

    run_dir = RUNS_PROJECT / RUN_NAME
    if run_dir.exists() and ((run_dir / "weights" / "best.pt").exists() or (run_dir / "weights" / "last.pt").exists()):
        raise RuntimeError(f"Target run directory {run_dir} already contains trained weights; refusing to overwrite.")

    model = YOLO(str(weights_path))
    print(
        f"CHECKPOINT_VERIFIED: path={weights_path} size_bytes={weights_path.stat().st_size} task={model.task}",
        flush=True,
    )

    run_dir.mkdir(parents=True, exist_ok=True)
    resource_log = []

    def monitor_epoch_end(trainer) -> None:
        snap = get_system_resources()
        alloc_mb = round(torch.cuda.memory_allocated(0) / (1024 ** 2), 1)
        reserved_mb = round(torch.cuda.memory_reserved(0) / (1024 ** 2), 1)
        peak_mb = round(torch.cuda.max_memory_allocated(0) / (1024 ** 2), 1)
        ep = getattr(trainer, "epoch", -1) + 1
        entry = {
            "epoch": ep,
            "vram_alloc_mb": alloc_mb,
            "vram_reserved_mb": reserved_mb,
            "vram_peak_mb": peak_mb,
            "vram_free_mb": snap["vram_free_mb"],
            "ram_avail_gb": snap["ram_avail_gb"],
            "ram_load_pct": snap["ram_load_pct"],
            "commit_avail_gb": snap["commit_avail_gb"],
        }
        resource_log.append(entry)
        (run_dir / "resource_monitor_log.json").write_text(json.dumps(resource_log, indent=2), encoding="utf-8")
        print(f"EPOCH_RESOURCE_MONITOR: {entry}", flush=True)
        if snap["ram_avail_gb"] < 0.25 and snap["commit_avail_gb"] < 0.75:
            print("SAFE_STOP: Critically low system RAM and commit headroom; stopping cleanly.", flush=True)
            trainer.stop = True
        if snap["vram_free_mb"] < 150.0:
            print("SAFE_STOP: Critically low free GPU VRAM; stopping cleanly.", flush=True)
            trainer.stop = True

    model.add_callback("on_fit_epoch_end", monitor_epoch_end)
    results = model.train(
        data=str(DATA_YAML),
        epochs=70,
        imgsz=640,
        batch=4,
        device=0,
        workers=0,
        cache=False,
        amp=True,
        patience=12,
        seed=42,
        deterministic=True,
        split="val",
        project=str(RUNS_PROJECT),
        name=RUN_NAME,
        exist_ok=True,
    )

    best_pt = run_dir / "weights" / "best.pt"
    last_pt = run_dir / "weights" / "last.pt"
    assert best_pt.exists(), f"Expected best.pt missing at {best_pt}"
    assert last_pt.exists(), f"Expected last.pt missing at {last_pt}"

    val_summary = extract_validation_metrics(results, EXPECTED_NAMES)
    summary_payload = {
        "dataset": str(DATA_YAML.as_posix()),
        "splits_used_for_training": ["train", "val"],
        "held_out_test_split_used": False,
        "weights": {
            "best_pt": str(best_pt.as_posix()),
            "best_bytes": best_pt.stat().st_size,
            "last_pt": str(last_pt.as_posix()),
            "last_bytes": last_pt.stat().st_size,
        },
        "epochs_monitored": len(resource_log),
        "validation_metrics": val_summary,
    }
    (run_dir / "validation_metrics_summary.json").write_text(
        json.dumps(summary_payload, indent=2), encoding="utf-8"
    )
    print("VALIDATION_METRICS_SUMMARY:", json.dumps(summary_payload, indent=2), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="ForestVigil AI Expanded 589-Image YOLOv8n Training")
    parser.add_argument("--check-only", action="store_true", help="Verify dataset and hardware resources only")
    parser.add_argument("--train", action="store_true", help="Run expanded training (train/val splits only)")
    parser.add_argument("--weights", type=Path, default=OFFICIAL_WEIGHTS, help="Official YOLOv8n pretrained checkpoint")
    args = parser.parse_args()

    if args.check_only or not args.train:
        res, ds_info = preflight_check(args.weights)
        print("DATASET_VERIFIED:", json.dumps(ds_info))
        print("SYSTEM_RESOURCES:", json.dumps(res))
        print("OFFICIAL_WEIGHTS:", args.weights, "bytes=", args.weights.stat().st_size)
        return 0

    train_expanded(args.weights)
    return 0


if __name__ == "__main__":
    sys.exit(main())
