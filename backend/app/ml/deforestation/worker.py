"""Isolated ChangeUNet bi-temporal deforestation worker running inside research/.venv-ml."""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict

import numpy as np
from PIL import Image
import torch
import torch.nn as nn
import torchvision.transforms.functional as TF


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


def _predict_pair(model: nn.Module, device: torch.device, req: Dict[str, Any]) -> Dict[str, Any]:
    before_path = Path(str(req.get("before", "")))
    after_path = Path(str(req.get("after", "")))
    if not before_path.is_file() or not after_path.is_file():
        return {"ok": False, "error_code": "image_missing", "error": "Both before and after image paths are required."}

    threshold = float(req.get("threshold", 0.50))
    t0 = time.time()
    try:
        # Exact training preprocessing: 256x256 RGB BILINEAR -> TF.to_tensor -> 6-channel concat
        img_a = Image.open(before_path).convert("RGB").resize((256, 256), Image.BILINEAR)
        img_b = Image.open(after_path).convert("RGB").resize((256, 256), Image.BILINEAR)
        x = torch.cat([TF.to_tensor(img_a), TF.to_tensor(img_b)], dim=0).unsqueeze(0).to(device)

        with torch.no_grad():
            with torch.amp.autocast("cuda", enabled=(device.type == "cuda")):
                logits = model(x)
            probs = torch.sigmoid(logits)[0, 0].detach().cpu().numpy()

        mask = (probs >= threshold).astype(np.uint8) * 255
        loss_pct = round(float((probs >= threshold).mean()) * 100.0, 2)
        mean_prob = round(float(probs.mean()), 4)
        max_prob = round(float(probs.max()), 4)

        mask_out = req.get("mask_out")
        if mask_out:
            mp = Path(str(mask_out))
            mp.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(mask, mode="L").save(mp)

        return {
            "ok": True,
            "input_size": [256, 256],
            "threshold": threshold,
            "canopy_loss_pct": loss_pct,
            "mean_prob": mean_prob,
            "max_prob": max_prob,
            "inference_ms": round((time.time() - t0) * 1000.0, 2),
        }
    except Exception as exc:
        return {"ok": False, "error_code": "inference_error", "error": str(exc)}


def main() -> int:
    parser = argparse.ArgumentParser(description="ForestVigil isolated ChangeUNet deforestation worker")
    parser.add_argument("--weights", required=True)
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()

    weights_path = Path(args.weights)
    if not weights_path.is_file():
        print(json.dumps({"ok": False, "error_code": "weights_missing", "error": f"Weights not found: {weights_path}"}), flush=True)
        return 2

    try:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = ChangeUNet(in_channels=6, base=32).to(device)
        model.load_state_dict(torch.load(weights_path, map_location=device, weights_only=True))
        model.eval()
    except Exception as exc:
        print(json.dumps({"ok": False, "error_code": "model_load_error", "error": str(exc)}), flush=True)
        return 4

    if args.serve:
        print(json.dumps({"ok": True, "ready": True, "weights_name": weights_path.name}), flush=True)
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except json.JSONDecodeError as exc:
                print(json.dumps({"ok": False, "error_code": "bad_request", "error": str(exc)}), flush=True)
                continue
            if req.get("cmd") == "shutdown":
                print(json.dumps({"ok": True, "shutdown": True}), flush=True)
                return 0
            print(json.dumps(_predict_pair(model, device, req)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
