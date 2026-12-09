"""ForestVigil AI – Step 9 Wildlife YOLOv8n Baseline Training & Evaluation Script.

Important scope disclaimer:
- Uses only the verified 100-image sample dataset at
  `research/datasets/sample_yolo/data.yaml` (70 train / 15 val / 15 test).
- 100 images are strictly a baseline pipeline verification and are NOT
  sufficient for production-level accuracy claims.
- Training uses ONLY `train` and `val` splits; the held-out `test` split is
  never used during training and is evaluated separately via `--eval-test`.
"""

import argparse
import ctypes
import shutil
import sys
from pathlib import Path

import torch
from ultralytics import YOLO

RESEARCH_DIR = Path(__file__).resolve().parent
DATA_YAML = RESEARCH_DIR / "datasets" / "sample_yolo" / "data.yaml"
DEFAULT_WEIGHTS = RESEARCH_DIR / "weights" / "yolov8n.pt"
RUNS_PROJECT = RESEARCH_DIR / "runs"
RUN_NAME = "wildlife_baseline"


def get_system_resources() -> dict:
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


def preflight_check(weights_path: Path, min_vram_mb: float = 2000.0, min_ram_gb: float = 1.5) -> dict:
    if not DATA_YAML.exists():
        raise FileNotFoundError(f"Dataset YAML not found: {DATA_YAML}")

    res = get_system_resources()
    if not res["cuda_available"]:
        raise RuntimeError("CUDA is not available to PyTorch; aborting GPU training.")
    if res["vram_free_mb"] < min_vram_mb:
        raise RuntimeError(
            f"Insufficient free GPU VRAM ({res['vram_free_mb']} MB < {min_vram_mb} MB)."
        )
    if res["ram_avail_gb"] < min_ram_gb:
        raise RuntimeError(
            f"Low free physical RAM ({res['ram_avail_gb']} GB < {min_ram_gb} GB; "
            f"load={res['ram_load_pct']}%). Close background apps before training."
        )
    if not weights_path.exists():
        raise FileNotFoundError(
            f"Pretrained checkpoint not found at {weights_path}. "
            "Obtain explicit approval before downloading yolov8n.pt."
        )
    return res


def train_baseline(weights_path: Path, epochs: int, batch: int, seed: int) -> None:
    res = preflight_check(weights_path)
    print("PREFLIGHT_OK:", res, flush=True)

    model = YOLO(str(weights_path))
    print(
        f"CHECKPOINT_VERIFIED: path={weights_path} size_bytes={weights_path.stat().st_size} "
        f"task={getattr(model, 'task', 'detect')}",
        flush=True,
    )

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
        print(f"EPOCH_RESOURCE_MONITOR: {entry}", flush=True)
        if snap["ram_avail_gb"] < 0.40 and snap["commit_avail_gb"] < 0.75:
            print("SAFE_STOP: Critically low system RAM and commit memory; stopping cleanly.", flush=True)
            trainer.stop = True
        if snap["vram_free_mb"] < 150.0:
            print("SAFE_STOP: Critically low free GPU VRAM; stopping cleanly.", flush=True)
            trainer.stop = True

    model.add_callback("on_fit_epoch_end", monitor_epoch_end)
    model.train(
        data=str(DATA_YAML),
        imgsz=640,
        batch=batch,
        device=0,
        workers=0,
        amp=True,
        cache=False,
        epochs=epochs,
        patience=8,
        seed=seed,
        deterministic=True,
        project=str(RUNS_PROJECT),
        name=RUN_NAME,
        exist_ok=True,
    )
    print("RESOURCE_MONITOR_SUMMARY_EPOCHS:", len(resource_log), flush=True)


def eval_test_split(weights_path: Path) -> None:
    if not weights_path.exists():
        raise FileNotFoundError(f"Weights not found for test evaluation: {weights_path}")
    model = YOLO(str(weights_path))
    metrics = model.val(
        data=str(DATA_YAML),
        split="test",
        imgsz=640,
        batch=4,
        device=0,
        workers=0,
        project=str(RUNS_PROJECT),
        name=f"{RUN_NAME}_test_eval",
        exist_ok=True,
    )
    print("HELD_OUT_TEST_METRICS:", metrics.results_dict)


def main() -> int:
    parser = argparse.ArgumentParser(description="ForestVigil AI Wildlife YOLOv8n Baseline")
    parser.add_argument("--check-only", action="store_true", help="Print resource & dataset check without training")
    parser.add_argument("--train", action="store_true", help="Run baseline training (train/val splits only)")
    parser.add_argument("--eval-test", action="store_true", help="Evaluate trained checkpoint on held-out test split")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS, help="Path to yolov8n.pt or trained best.pt")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.check_only or (not args.train and not args.eval_test):
        print("SYSTEM_RESOURCES:", get_system_resources())
        print("WEIGHTS_PATH:", args.weights, "exists=", args.weights.exists())
        print("DATA_YAML:", DATA_YAML, "exists=", DATA_YAML.exists())
        return 0

    if args.train:
        train_baseline(args.weights, epochs=args.epochs, batch=args.batch, seed=args.seed)
    if args.eval_test:
        eval_test_split(args.weights)
    return 0


if __name__ == "__main__":
    sys.exit(main())
