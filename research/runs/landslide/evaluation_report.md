# Landslide Segmentation – Evaluation Report

- **Dataset:** `ibm-nasa-geospatial/Landslide4sense` (CC-BY-4.0)
- **Splits:** `800` train / `245` val / `300` held-out test (`0` SHA-256 overlap)
- **Architecture:** `LandslideUNet` (14-channel Sentinel-2 + ALOS PALSAR DEM/Slope U-Net, `128x128`, `batch=4`, `AMP=True`)
- **GPU:** NVIDIA GeForce RTX 3050 6GB Laptop GPU
- **Epochs Run:** 15 (Best Epoch: `5`, Duration: `156.75s`)
- **Best Validation:** IoU `0.3624`, Dice `0.532`, Precision `0.4058`, Recall `0.7722`
- **Held-Out Test (`300` patches):** IoU `0.3883`, Dice `0.5594`, Precision `0.4345`, Recall `0.7851`, Pixel Acc `0.9757`
- **Checkpoint:** `research/runs/landslide/best.pt`
