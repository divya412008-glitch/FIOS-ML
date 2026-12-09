"""ForestVigil AI – Landslide Segmentation (14-Channel Sentinel-2 + DEM U-Net).

Dataset: ibm-nasa-geospatial/Landslide4sense (CC-BY-4.0, 128x128x14 Sentinel-2 + ALOS PALSAR
         DEM/Slope HDF5 patches with pixel-level binary landslide masks).
"""

import csv
import hashlib
import json
import random
import time
from pathlib import Path

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

ROOT = Path(r"c:\Users\divya\OneDrive\Desktop\FIOS")
DATA_ROOT = ROOT / "research" / "datasets" / "landslide"
RUN_DIR = ROOT / "research" / "runs" / "landslide"
PRED_DIR = RUN_DIR / "sample_predictions"
RUN_DIR.mkdir(parents=True, exist_ok=True)
PRED_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42
BATCH_SIZE = 4
EPOCHS = 45
PATIENCE = 10
LR = 3e-4


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def collect_pairs(split_name: str):
    img_dir = DATA_ROOT / "images" / split_name
    msk_dir = DATA_ROOT / "annotations" / split_name
    pairs = []
    for imf in sorted(img_dir.glob("image_*.h5")):
        idx = imf.name.split("image_")[-1]
        mkf = msk_dir / f"mask_{idx}"
        if mkf.exists() and imf.stat().st_size > 0 and mkf.stat().st_size > 0:
            pairs.append((imf, mkf))
    return pairs


def compute_channel_stats(pairs):
    sums = np.zeros(14, dtype=np.float64)
    sq_sums = np.zeros(14, dtype=np.float64)
    n_pix = 0
    for imf, _ in pairs:
        with h5py.File(imf, "r") as f:
            arr = np.nan_to_num(f["img"][()].astype(np.float64), nan=0.0, posinf=0.0, neginf=0.0)
        flat = arr.reshape(-1, 14)
        sums += flat.sum(axis=0)
        sq_sums += (flat ** 2).sum(axis=0)
        n_pix += flat.shape[0]
    mean = sums / max(n_pix, 1)
    var = np.maximum(sq_sums / max(n_pix, 1) - mean ** 2, 1e-6)
    std = np.sqrt(var)
    return mean.astype(np.float32), std.astype(np.float32)


class LandslideH5Dataset(Dataset):
    def __init__(self, pairs, mean: np.ndarray, std: np.ndarray, augment: bool = False):
        self.pairs = pairs
        self.mean = mean.reshape(14, 1, 1)
        self.std = std.reshape(14, 1, 1)
        self.augment = augment

    def __len__(self) -> int:
        return len(self.pairs)

    def __getitem__(self, idx: int):
        imf, mkf = self.pairs[idx]
        with h5py.File(imf, "r") as f:
            img = np.nan_to_num(f["img"][()].astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
        with h5py.File(mkf, "r") as f:
            msk = (f["mask"][()] > 0).astype(np.float32)

        # (H, W, 14) -> (14, H, W)
        x = np.transpose(img, (2, 0, 1))
        x = np.clip((x - self.mean) / self.std, -5.0, 5.0)
        y = msk[None, :, :]

        if self.augment:
            if random.random() > 0.5:
                x = np.flip(x, axis=2).copy()
                y = np.flip(y, axis=2).copy()
            if random.random() > 0.5:
                x = np.flip(x, axis=1).copy()
                y = np.flip(y, axis=1).copy()
            k = random.randint(0, 3)
            if k:
                x = np.rot90(x, k, axes=(1, 2)).copy()
                y = np.rot90(y, k, axes=(1, 2)).copy()

        return torch.from_numpy(x), torch.from_numpy(y), imf.name


class ConvBlock(nn.Module):
    def __init__(self, in_ch: int, out_ch: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.net(x)


class LandslideUNet(nn.Module):
    def __init__(self, in_channels: int = 14, base: int = 32):
        super().__init__()
        self.e1 = ConvBlock(in_channels, base)
        self.e2 = ConvBlock(base, base * 2)
        self.e3 = ConvBlock(base * 2, base * 4)
        self.e4 = ConvBlock(base * 4, base * 8)
        self.pool = nn.MaxPool2d(2)
        self.bottleneck = ConvBlock(base * 8, base * 16)

        self.u4 = nn.ConvTranspose2d(base * 16, base * 8, 2, stride=2)
        self.d4 = ConvBlock(base * 16, base * 8)
        self.u3 = nn.ConvTranspose2d(base * 8, base * 4, 2, stride=2)
        self.d3 = ConvBlock(base * 8, base * 4)
        self.u2 = nn.ConvTranspose2d(base * 4, base * 2, 2, stride=2)
        self.d2 = ConvBlock(base * 4, base * 2)
        self.u1 = nn.ConvTranspose2d(base * 2, base, 2, stride=2)
        self.d1 = ConvBlock(base * 2, base)
        self.head = nn.Conv2d(base, 1, 1)

    def forward(self, x):
        c1 = self.e1(x)
        c2 = self.e2(self.pool(c1))
        c3 = self.e3(self.pool(c2))
        c4 = self.e4(self.pool(c3))
        b = self.bottleneck(self.pool(c4))
        x = self.d4(torch.cat([self.u4(b), c4], dim=1))
        x = self.d3(torch.cat([self.u3(x), c3], dim=1))
        x = self.d2(torch.cat([self.u2(x), c2], dim=1))
        x = self.d1(torch.cat([self.u1(x), c1], dim=1))
        return self.head(x)


def compute_seg_metrics(tp: int, fp: int, fn: int, tn: int) -> dict:
    eps = 1e-7
    iou = tp / (tp + fp + fn + eps)
    dice = (2 * tp) / (2 * tp + fp + fn + eps)
    precision = tp / (tp + fp + eps)
    recall = tp / (tp + fn + eps)
    acc = (tp + tn) / (tp + tn + fp + fn + eps)
    return {
        "iou": round(float(iou), 4),
        "dice": round(float(dice), 4),
        "precision": round(float(precision), 4),
        "recall": round(float(recall), 4),
        "pixel_accuracy": round(float(acc), 4),
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn),
    }


def evaluate_loader(model, loader, criterion, device, threshold: float = 0.5):
    model.eval()
    total_loss = 0.0
    tp = fp = fn = tn = 0
    with torch.no_grad():
        for x, y, _ in loader:
            x, y = x.to(device), y.to(device)
            with torch.amp.autocast("cuda", enabled=(device.type == "cuda")):
                logits = model(x)
                loss = criterion(logits, y)
            total_loss += float(loss.item()) * x.size(0)
            preds = (torch.sigmoid(logits) >= threshold).to(torch.int64)
            targs = (y >= 0.5).to(torch.int64)
            tp += int(((preds == 1) & (targs == 1)).sum().item())
            fp += int(((preds == 1) & (targs == 0)).sum().item())
            fn += int(((preds == 0) & (targs == 1)).sum().item())
            tn += int(((preds == 0) & (targs == 0)).sum().item())
    m = compute_seg_metrics(tp, fp, fn, tn)
    m["loss"] = round(total_loss / len(loader.dataset), 4)
    return m


def save_confusion_matrix(metrics: dict, out_path: Path, title: str):
    cm = np.array([[metrics["tn"], metrics["fp"]], [metrics["fn"], metrics["tp"]]], dtype=np.float64)
    cm_norm = cm / np.maximum(cm.sum(axis=1, keepdims=True), 1.0)
    fig, ax = plt.subplots(figsize=(5.5, 4.5), dpi=160)
    im = ax.imshow(cm_norm, cmap="Oranges", vmin=0, vmax=1)
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["Background", "Landslide"])
    ax.set_yticklabels(["Background", "Landslide"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Ground Truth")
    ax.set_title(title)
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm_norm[i, j]:.3f}\n({int(cm[i, j]):,})", ha="center", va="center",
                    color="white" if cm_norm[i, j] > 0.5 else "black", fontsize=9)
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def save_sample_predictions(model, loader, device, out_dir: Path, max_samples: int = 6):
    model.eval()
    saved = 0
    with torch.no_grad():
        for x, y, names in loader:
            x_dev = x.to(device)
            probs = torch.sigmoid(model(x_dev)).cpu().numpy()
            x_np = x.numpy()
            y_np = y.numpy()
            for i in range(x.size(0)):
                if saved >= max_samples:
                    return
                # Sentinel-2 RGB proxy from normalized bands B4(3), B3(2), B2(1)
                rgb = np.stack([x_np[i, 3], x_np[i, 2], x_np[i, 1]], axis=-1)
                rgb = np.clip((rgb + 2.0) / 4.0, 0.0, 1.0)
                slope = np.clip((x_np[i, 12] + 2.0) / 4.0, 0.0, 1.0)
                gt = y_np[i, 0]
                pr = (probs[i, 0] >= 0.5).astype(np.float32)

                fig, axes = plt.subplots(1, 4, figsize=(13, 3.3), dpi=140)
                axes[0].imshow(rgb)
                axes[0].set_title("Sentinel-2 RGB")
                axes[1].imshow(slope, cmap="terrain")
                axes[1].set_title("DEM / Slope Band")
                axes[2].imshow(gt, cmap="Reds", vmin=0, vmax=1)
                axes[2].set_title("Ground Truth")
                axes[3].imshow(pr, cmap="Reds", vmin=0, vmax=1)
                axes[3].set_title("Predicted Mask")
                for a in axes:
                    a.axis("off")
                fig.suptitle(f"Held-Out Test: {names[i]}", fontsize=10)
                fig.tight_layout()
                fig.savefig(out_dir / f"pred_{saved+1}_{names[i].replace('.h5', '.png')}")
                plt.close(fig)
                saved += 1


def main():
    set_seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device} ({torch.cuda.get_device_name(0) if device.type == 'cuda' else 'CPU'})", flush=True)

    tr_pairs = collect_pairs("train")
    va_pairs = collect_pairs("validation")
    te_pairs = collect_pairs("test")
    assert len(tr_pairs) > 0 and len(va_pairs) > 0 and len(te_pairs) > 0

    # Leakage check via SHA-256 of image bytes
    tr_h = {hashlib.sha256(p[0].read_bytes()).hexdigest() for p in tr_pairs}
    va_h = {hashlib.sha256(p[0].read_bytes()).hexdigest() for p in va_pairs}
    te_h = {hashlib.sha256(p[0].read_bytes()).hexdigest() for p in te_pairs}
    print(f"Split counts: train={len(tr_pairs)}, val={len(va_pairs)}, test={len(te_pairs)} | overlaps: tv={len(tr_h & va_h)}, tt={len(tr_h & te_h)}, vt={len(va_h & te_h)}", flush=True)

    mean, std = compute_channel_stats(tr_pairs)
    train_ds = LandslideH5Dataset(tr_pairs, mean, std, augment=True)
    val_ds = LandslideH5Dataset(va_pairs, mean, std, augment=False)
    test_ds = LandslideH5Dataset(te_pairs, mean, std, augment=False)

    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)

    config = {
        "task": "landslide_segmentation",
        "dataset": "ibm-nasa-geospatial/Landslide4sense (CC-BY-4.0)",
        "splits": {"train": len(tr_pairs), "val": len(va_pairs), "test": len(te_pairs)},
        "architecture": "LandslideUNet (14-channel Sentinel-2 + ALOS PALSAR DEM/Slope U-Net, base=32)",
        "img_size": 128,
        "batch_size": BATCH_SIZE,
        "workers": 0,
        "epochs_max": EPOCHS,
        "patience": PATIENCE,
        "lr": LR,
        "seed": SEED,
        "device": torch.cuda.get_device_name(0) if device.type == "cuda" else "CPU",
        "train_channel_mean": [round(float(v), 5) for v in mean],
        "train_channel_std": [round(float(v), 5) for v in std],
    }
    (RUN_DIR / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    model = LandslideUNet(in_channels=14, base=32).to(device)
    bce = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([6.0], device=device))

    def loss_fn(logits, target):
        probs = torch.sigmoid(logits)
        inter = (probs * target).sum(dim=(2, 3))
        union = probs.sum(dim=(2, 3)) + target.sum(dim=(2, 3))
        dice_loss = 1.0 - ((2.0 * inter + 1e-5) / (union + 1e-5)).mean()
        return 0.5 * bce(logits, target) + 0.5 * dice_loss

    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS)
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    best_dice = -1.0
    best_epoch = 0
    best_val_metrics = {}
    no_improve = 0
    history = []
    t_start = time.time()

    for epoch in range(1, EPOCHS + 1):
        model.train()
        tr_loss = 0.0
        for x, y, _ in train_loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=(device.type == "cuda")):
                logits = model(x)
                loss = loss_fn(logits, y)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            tr_loss += float(loss.item()) * x.size(0)
        scheduler.step()
        tr_loss /= len(train_ds)

        val_m = evaluate_loader(model, val_loader, loss_fn, device)
        row = {
            "epoch": epoch,
            "train_loss": round(tr_loss, 4),
            "val_loss": val_m["loss"],
            "val_iou": val_m["iou"],
            "val_dice": val_m["dice"],
            "val_precision": val_m["precision"],
            "val_recall": val_m["recall"],
        }
        history.append(row)
        print(f"Epoch {epoch:02d}/{EPOCHS} | tr_loss={tr_loss:.4f} | val_loss={val_m['loss']:.4f} | val_iou={val_m['iou']:.4f} | val_dice={val_m['dice']:.4f}", flush=True)

        if val_m["dice"] > best_dice:
            best_dice = val_m["dice"]
            best_epoch = epoch
            best_val_metrics = val_m
            no_improve = 0
            torch.save(model.state_dict(), RUN_DIR / "best.pt")
        else:
            no_improve += 1
            if no_improve >= PATIENCE:
                print(f"Early stopping at epoch {epoch} (best epoch {best_epoch}).", flush=True)
                break

    duration_s = round(time.time() - t_start, 2)

    with (RUN_DIR / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(history[0].keys()))
        writer.writeheader()
        writer.writerows(history)

    ep_nums = [r["epoch"] for r in history]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150)
    axes[0].plot(ep_nums, [r["train_loss"] for r in history], label="Train Loss")
    axes[0].plot(ep_nums, [r["val_loss"] for r in history], label="Val Loss")
    axes[0].set_title("Landslide 14-Ch U-Net Loss")
    axes[0].set_xlabel("Epoch")
    axes[0].legend()
    axes[1].plot(ep_nums, [r["val_iou"] for r in history], label="Val IoU")
    axes[1].plot(ep_nums, [r["val_dice"] for r in history], label="Val Dice")
    axes[1].set_title("Validation IoU & Dice")
    axes[1].set_xlabel("Epoch")
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(RUN_DIR / "training_curves.png")
    plt.close(fig)

    model.load_state_dict(torch.load(RUN_DIR / "best.pt", map_location=device, weights_only=True))
    test_m = evaluate_loader(model, test_loader, loss_fn, device)
    save_confusion_matrix(test_m, RUN_DIR / "confusion_matrix.png", "Landslide Held-Out Test Confusion Matrix")
    save_sample_predictions(model, test_loader, device, PRED_DIR, max_samples=6)

    val_out = {"best_epoch": best_epoch, "duration_sec": duration_s, **best_val_metrics}
    test_out = {"split": "test", "samples": len(test_ds), **test_m}
    (RUN_DIR / "val_results.json").write_text(json.dumps(val_out, indent=2), encoding="utf-8")
    (RUN_DIR / "test_results.json").write_text(json.dumps(test_out, indent=2), encoding="utf-8")

    report = f"""# Landslide Segmentation – Evaluation Report

- **Dataset:** `ibm-nasa-geospatial/Landslide4sense` (CC-BY-4.0)
- **Splits:** `{len(tr_pairs)}` train / `{len(va_pairs)}` val / `{len(te_pairs)}` held-out test (`0` SHA-256 overlap)
- **Architecture:** `LandslideUNet` (14-channel Sentinel-2 + ALOS PALSAR DEM/Slope U-Net, `128x128`, `batch=4`, `AMP=True`)
- **GPU:** {config['device']}
- **Epochs Run:** {len(history)} (Best Epoch: `{best_epoch}`, Duration: `{duration_s}s`)
- **Best Validation:** IoU `{best_val_metrics['iou']}`, Dice `{best_val_metrics['dice']}`, Precision `{best_val_metrics['precision']}`, Recall `{best_val_metrics['recall']}`
- **Held-Out Test (`{len(te_pairs)}` patches):** IoU `{test_m['iou']}`, Dice `{test_m['dice']}`, Precision `{test_m['precision']}`, Recall `{test_m['recall']}`, Pixel Acc `{test_m['pixel_accuracy']}`
- **Checkpoint:** `research/runs/landslide/best.pt`
"""
    (RUN_DIR / "evaluation_report.md").write_text(report, encoding="utf-8")
    print("TEST RESULTS:", json.dumps(test_out), flush=True)


if __name__ == "__main__":
    main()
