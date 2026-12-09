"""ForestVigil AI – Deforestation Change Detection (6-Channel Siamese/Concat U-Net).

Dataset: JimmyBrocko/Forest-Change (MIT License, 334 bi-temporal 480x480 satellite pairs:
         270 train, 31 val, 33 held-out test; 0 split overlap).
"""

import csv
import json
import random
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
import torchvision.transforms.functional as TF

ROOT = Path(r"c:\Users\divya\OneDrive\Desktop\FIOS")
DATA_ROOT = ROOT / "research" / "datasets" / "deforestation" / "Forest-Change-dataset" / "images"
RUN_DIR = ROOT / "research" / "runs" / "deforestation"
PRED_DIR = RUN_DIR / "sample_predictions"
RUN_DIR.mkdir(parents=True, exist_ok=True)
PRED_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42
IMG_SIZE = 256
BATCH_SIZE = 4
EPOCHS = 45
PATIENCE = 10
LR = 3e-4


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


class ForestChangeDataset(Dataset):
    def __init__(self, split_dir: Path, img_size: int = 256, augment: bool = False):
        self.a_files = sorted((split_dir / "A").glob("*.png"))
        self.b_files = sorted((split_dir / "B").glob("*.png"))
        self.l_files = sorted((split_dir / "label").glob("*.png"))
        assert len(self.a_files) == len(self.b_files) == len(self.l_files) > 0
        self.img_size = img_size
        self.augment = augment

    def __len__(self) -> int:
        return len(self.a_files)

    def __getitem__(self, idx: int):
        img_a = Image.open(self.a_files[idx]).convert("RGB").resize((self.img_size, self.img_size), Image.BILINEAR)
        img_b = Image.open(self.b_files[idx]).convert("RGB").resize((self.img_size, self.img_size), Image.BILINEAR)
        mask = Image.open(self.l_files[idx]).convert("L").resize((self.img_size, self.img_size), Image.NEAREST)

        if self.augment:
            if random.random() > 0.5:
                img_a = TF.hflip(img_a)
                img_b = TF.hflip(img_b)
                mask = TF.hflip(mask)
            if random.random() > 0.5:
                img_a = TF.vflip(img_a)
                img_b = TF.vflip(img_b)
                mask = TF.vflip(mask)
            k = random.randint(0, 3)
            if k:
                img_a = img_a.rotate(90 * k)
                img_b = img_b.rotate(90 * k)
                mask = mask.rotate(90 * k)

        ta = TF.to_tensor(img_a)
        tb = TF.to_tensor(img_b)
        x = torch.cat([ta, tb], dim=0)  # (6, H, W)
        m_arr = (np.array(mask, dtype=np.float32) >= 128.0).astype(np.float32)
        y = torch.from_numpy(m_arr).unsqueeze(0)  # (1, H, W)
        return x, y, self.a_files[idx].name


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


class ChangeUNet(nn.Module):
    def __init__(self, in_channels: int = 6, base: int = 32):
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
    metrics = compute_seg_metrics(tp, fp, fn, tn)
    metrics["loss"] = round(total_loss / len(loader.dataset), 4)
    return metrics


def save_confusion_matrix(metrics: dict, out_path: Path, title: str):
    cm = np.array([[metrics["tn"], metrics["fp"]], [metrics["fn"], metrics["tp"]]], dtype=np.float64)
    cm_norm = cm / np.maximum(cm.sum(axis=1, keepdims=True), 1.0)
    fig, ax = plt.subplots(figsize=(5.5, 4.5), dpi=160)
    im = ax.imshow(cm_norm, cmap="Greens", vmin=0, vmax=1)
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["No Change", "Deforestation"])
    ax.set_yticklabels(["No Change", "Deforestation"])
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
            x = x.to(device)
            probs = torch.sigmoid(model(x)).cpu().numpy()
            x_np = x.cpu().numpy()
            y_np = y.numpy()
            for i in range(x.size(0)):
                if saved >= max_samples:
                    return
                img_a = np.transpose(x_np[i, :3], (1, 2, 0))
                img_b = np.transpose(x_np[i, 3:], (1, 2, 0))
                gt = y_np[i, 0]
                pr = (probs[i, 0] >= 0.5).astype(np.float32)

                fig, axes = plt.subplots(1, 4, figsize=(13, 3.3), dpi=140)
                axes[0].imshow(np.clip(img_a, 0, 1))
                axes[0].set_title("Before (T1)")
                axes[1].imshow(np.clip(img_b, 0, 1))
                axes[1].set_title("After (T2)")
                axes[2].imshow(gt, cmap="Reds", vmin=0, vmax=1)
                axes[2].set_title("Ground Truth")
                axes[3].imshow(pr, cmap="Reds", vmin=0, vmax=1)
                axes[3].set_title("Predicted Mask")
                for a in axes:
                    a.axis("off")
                fig.suptitle(f"Held-Out Test: {names[i]}", fontsize=10)
                fig.tight_layout()
                fig.savefig(out_dir / f"pred_{saved+1}_{names[i]}")
                plt.close(fig)
                saved += 1


def main():
    set_seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device} ({torch.cuda.get_device_name(0) if device.type == 'cuda' else 'CPU'})")

    train_ds = ForestChangeDataset(DATA_ROOT / "train", img_size=IMG_SIZE, augment=True)
    val_ds = ForestChangeDataset(DATA_ROOT / "val", img_size=IMG_SIZE, augment=False)
    test_ds = ForestChangeDataset(DATA_ROOT / "test", img_size=IMG_SIZE, augment=False)

    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)

    config = {
        "task": "deforestation_change_detection",
        "dataset": "JimmyBrocko/Forest-Change (MIT)",
        "splits": {"train": len(train_ds), "val": len(val_ds), "test": len(test_ds)},
        "architecture": "ChangeUNet (6-channel before+after RGB U-Net, base=32)",
        "img_size": IMG_SIZE,
        "batch_size": BATCH_SIZE,
        "workers": 0,
        "epochs_max": EPOCHS,
        "patience": PATIENCE,
        "lr": LR,
        "seed": SEED,
        "device": torch.cuda.get_device_name(0) if device.type == "cuda" else "CPU",
    }
    (RUN_DIR / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    model = ChangeUNet(in_channels=6, base=32).to(device)
    pos_weight = torch.tensor([4.0], device=device)
    bce = nn.BCEWithLogitsLoss(pos_weight=pos_weight)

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
        print(f"Epoch {epoch:02d}/{EPOCHS} | tr_loss={tr_loss:.4f} | val_loss={val_m['loss']:.4f} | val_iou={val_m['iou']:.4f} | val_dice={val_m['dice']:.4f}")

        if val_m["dice"] > best_dice:
            best_dice = val_m["dice"]
            best_epoch = epoch
            best_val_metrics = val_m
            no_improve = 0
            torch.save(model.state_dict(), RUN_DIR / "best.pt")
        else:
            no_improve += 1
            if no_improve >= PATIENCE:
                print(f"Early stopping triggered at epoch {epoch} (best epoch {best_epoch}).")
                break

    duration_s = round(time.time() - t_start, 2)

    # Save CSV & Training Curves
    with (RUN_DIR / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(history[0].keys()))
        writer.writeheader()
        writer.writerows(history)

    ep_nums = [r["epoch"] for r in history]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150)
    axes[0].plot(ep_nums, [r["train_loss"] for r in history], label="Train Loss")
    axes[0].plot(ep_nums, [r["val_loss"] for r in history], label="Val Loss")
    axes[0].set_title("Deforestation ChangeUNet Loss")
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

    # Load best checkpoint & evaluate on HELD-OUT TEST SPLIT ONLY
    model.load_state_dict(torch.load(RUN_DIR / "best.pt", map_location=device, weights_only=True))
    test_m = evaluate_loader(model, test_loader, loss_fn, device)
    save_confusion_matrix(test_m, RUN_DIR / "confusion_matrix.png", "Deforestation Held-Out Test Confusion Matrix")
    save_sample_predictions(model, test_loader, device, PRED_DIR, max_samples=6)

    val_out = {"best_epoch": best_epoch, "duration_sec": duration_s, **best_val_metrics}
    test_out = {"split": "test", "samples": len(test_ds), **test_m}
    (RUN_DIR / "val_results.json").write_text(json.dumps(val_out, indent=2), encoding="utf-8")
    (RUN_DIR / "test_results.json").write_text(json.dumps(test_out, indent=2), encoding="utf-8")

    report = f"""# Deforestation Change Detection – Evaluation Report

- **Dataset:** `JimmyBrocko/Forest-Change` (MIT License)
- **Splits:** `270` train / `31` val / `33` held-out test (`0` overlap)
- **Architecture:** `ChangeUNet` (6-channel Before+After RGB U-Net, `256x256`, `batch=4`, `AMP=True`)
- **GPU:** {config['device']}
- **Epochs Run:** {len(history)} (Best Epoch: `{best_epoch}`, Duration: `{duration_s}s`)
- **Best Validation:** IoU `{best_val_metrics['iou']}`, Dice `{best_val_metrics['dice']}`, Precision `{best_val_metrics['precision']}`, Recall `{best_val_metrics['recall']}`
- **Held-Out Test (`33` pairs):** IoU `{test_m['iou']}`, Dice `{test_m['dice']}`, Precision `{test_m['precision']}`, Recall `{test_m['recall']}`, Pixel Acc `{test_m['pixel_accuracy']}`
- **Checkpoint:** `research/runs/deforestation/best.pt`
"""
    (RUN_DIR / "evaluation_report.md").write_text(report, encoding="utf-8")
    print("TEST RESULTS:", json.dumps(test_out))


if __name__ == "__main__":
    main()
