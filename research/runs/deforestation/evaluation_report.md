# Deforestation Change Detection – Evaluation Report

- **Dataset:** `JimmyBrocko/Forest-Change` (MIT License)
- **Splits:** `270` train / `31` val / `33` held-out test (`0` overlap)
- **Architecture:** `ChangeUNet` (6-channel Before+After RGB U-Net, `256x256`, `batch=4`, `AMP=True`)
- **GPU:** NVIDIA GeForce RTX 3050 6GB Laptop GPU
- **Epochs Run:** 36 (Best Epoch: `26`, Duration: `232.07s`)
- **Best Validation:** IoU `0.4709`, Dice `0.6403`, Precision `0.6286`, Recall `0.6523`
- **Held-Out Test (`33` pairs):** IoU `0.3955`, Dice `0.5668`, Precision `0.544`, Recall `0.5916`, Pixel Acc `0.9605`
- **Checkpoint:** `research/runs/deforestation/best.pt`
