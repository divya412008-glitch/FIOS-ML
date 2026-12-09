# ForestVigil AI — Held-Out Test Evaluation Report (`wildlife_expanded_600`)

**Date:** 2026-12-09  
**Model Checkpoint:** `research/runs/wildlife_expanded_600/weights/best.pt`  
**Dataset Config:** `research/datasets/expanded_600/data.yaml`  
**Evaluated Split:** `test` ONLY (`90` held-out images: `83` wildlife frames / `91` boxes + `7` empty background frames / `0` boxes)  
**Evaluation Output Folder:** `research/runs/wildlife_expanded_600/test_evaluation/`

---

## 1. Isolation, Integrity & Non-Modification Proof

1. **Test Split Isolation (`test` vs `train` & `val`):**
   - Verified on both [expanded_600_manifest.json](file:///c:/Users/divya/OneDrive/Desktop/FIOS/research/datasets/expanded_600/expanded_600_manifest.json) and raw files on disk (`images/{train,val,test}`):
     - `test_imgs = 90` (`412 train`, `87 val`, `90 test`)
     - Filename overlap: **`0`**
     - Manifest & on-disk SHA-256 overlap: **`0`**
     - `(source_dataset, seq_id)` overlap: **`0`**
   - Training configuration ([args.yaml](file:///c:/Users/divya/OneDrive/Desktop/FIOS/research/runs/wildlife_expanded_600/args.yaml)) confirms `split: val` was used during training (`test` was never used for training, early stopping, or model selection).
2. **Checkpoint Immutability (`best.pt`):**
   - SHA-256 before evaluation: `df9e3dd1c271df69a98f289786824f45b42278d00ebb82f41ecf0cbb5d996b38`
   - SHA-256 after evaluation & extra confidence checks: `df9e3dd1c271df69a98f289786824f45b42278d00ebb82f41ecf0cbb5d996b38` (`model_sha256_unchanged: true`)
   - Model architecture: `73` layers, `3,133,679` parameters, `8.6 GFLOPs` (`YOLOv8n`).

---

## 2. Held-Out Test Metrics (`split="test"`, `90` Images / `91` Instances)

### Overall Metrics
- **Precision (`P`):** **`0.8133`** (`0.813`)
- **Recall (`R`):** **`0.7185`** (`0.718`)
- **mAP50:** **`0.8166`** (`0.817`)
- **mAP50-95:** **`0.5837`** (`0.584`)
- **Peak F1 Score (`BoxF1_curve.png`):** **`0.74`** at confidence threshold **`0.594`**

### Per-Class Metrics

| Class | Test Images | Test Boxes | Precision (`P`) | Recall (`R`) | mAP50 | mAP50-95 | Notes |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `0: deer` | `23` | `24` | `0.9102` | `0.4583` | **`0.7154`** | `0.5180` | Balanced across Sambar (`13`) + Muntjac (`10`) |
| `1: wild_boar` | `23` | `29` | `0.8176` | `0.6552` | **`0.8287`** | `0.6688` | Strong across SWG + WCS domains |
| `2: asian_elephant` | `17` | `18` | `0.8296` | `0.8123` | **`0.8668`** | `0.5631` | High detection coverage (`17/18` matched in CM) |
| `3: leopard` | `3` | `3` | `0.6349` | `0.6667` | **`0.6849`** | `0.5772` | **Only `3` test instances** (high statistical variance) |
| `4: tiger` | `17` | `17` | `0.8743` | `1.0000` | **`0.9875`** | `0.5912` | `100%` recall (`17/17` detected) |
| `empty` (negatives) | `7` | `0` | — | — | — | — | `0/7` false positives at `conf >= 0.25` and `conf >= 0.40` |

### Inference Speed (`NVIDIA GeForce RTX 3050 6GB`, `imgsz=640`, `batch=4`)
- **Preprocess:** `0.34 ms/image`
- **Inference:** **`6.46 ms/image`**
- **Postprocess:** `1.01 ms/image`
- **Total End-to-End:** `~7.81 ms/image` (`0` warnings during evaluation)

---

## 3. Visualizations & Confusion Analysis (Observed Errors)

Generated artifacts in `research/runs/wildlife_expanded_600/test_evaluation/`:
- Confusion matrices: `confusion_matrix.png`, `confusion_matrix_normalized.png`
- Curves: `BoxPR_curve.png`, `BoxF1_curve.png`, `BoxP_curve.png`, `BoxR_curve.png`
- Test prediction/label grids: `val_batch0_labels.jpg` / `val_batch0_pred.jpg`, `val_batch1_labels.jpg` / `val_batch1_pred.jpg`, `val_batch2_labels.jpg` / `val_batch2_pred.jpg`

### Observed False Positives & Missed Detections
From inspecting `confusion_matrix.png`, `confusion_matrix_normalized.png`, and `val_batch{0,1,2}_{labels,pred}.jpg`:
1. **Empty Background Performance (`0 / 7` operational false positives):**
   - On all `7` held-out empty background camera-trap images (`val_batch0_pred.jpg`, `val_batch1_pred.jpg`, plus direct `predict()` checks at `conf=0.25` and `conf=0.40`), the model produced **`0` false-positive boxes**.
   - Note: Raw counts `563`, `396`, `796`, `59`, `299` in the `background` column of Ultralytics `confusion_matrix.png` reflect sub-threshold (`conf` down to `0.001`) validation sweep candidates rather than operational detections (`total_pred_boxes=92` across all `90` images at `conf=0.25`, `81` at `conf=0.40`).
2. **Dark/Occluded Deer Misses (`deer` recall `0.4583`):**
   - `3` ground-truth deer boxes (`12%`) went undetected (`predicted=background`), visibly illustrated by `wcs_deer_animals_0328_0551.jpg` (`val_batch2_pred.jpg`, top-right), where a dark Sambar stands partially occluded behind tree trunks in heavy night shadow.
   - `deer` also shows minor inter-class confusion (`2` predicted as `wild_boar`, `2` as `asian_elephant`, `1` as `tiger`).
3. **Extreme Close-Up / Glare Misclassification (`asian_elephant`):**
   - `wcs_asian_elephant_animals_0329_0865.jpg` (`val_batch1_pred.jpg`, top-right) — a carried-over flash-blown close-up filling ~90% of the frame — triggered a low-confidence **`tiger 0.3`** box instead of `asian_elephant`.
   - `wcs_asian_elephant_animals_0329_0040.jpg` (`val_batch2_pred.jpg`, bottom-right) shows an extra overlapping `asian_elephant 0.3` box alongside `0.5` and `0.6` boxes on close-up legs/trunk.
4. **Low-Confidence Secondary Overlap (`wild_boar` vs `deer`):**
   - `wcs_wild_boar_animals_0328_0339.jpg` (`val_batch2_pred.jpg`, top-left) shows correct `wild_boar 0.7` plus a secondary overlapping `deer 0.3` box (filtered out above `conf=0.35–0.40`).
5. **Leopard Confusion (`1/3` instance):**
   - Out of `3` leopard test boxes, `2` (`67%`) matched `leopard` and `1` (`33%`) was predicted as `tiger`.

---

## 4. Comparison With Previous `260`-Image Model (`wildlife_expanded_260`)

> **Important Benchmark Caveat:** The `260`-image model was evaluated on its own **`39`-image test set** (`expanded_300`, containing `0` empty backgrounds and `0` Muntjac test deer), whereas the `589`-image model was evaluated on the expanded **`90`-image test set** (`expanded_600`, adding `51` new test images including `10` Muntjac deer, `14` wild boar, `8` elephant, `8` tiger, and `7` empty backgrounds). Therefore, **this is not a controlled identical-test-set comparison**.

| Metric / Class | `expanded_260` Test (`39` imgs, `0` empty) | `expanded_600` Test (`90` imgs, `7` empty) | Reference Change *(Non-Identical Test Sets)* |
| :--- | ---: | ---: | :--- |
| **Overall Precision (`P`)** | `0.5868` | **`0.8133`** | `+0.2265` |
| **Overall Recall (`R`)** | `0.5517` | **`0.7185`** | `+0.1668` |
| **Overall mAP50** | `0.6581` | **`0.8166`** | `+0.1585` |
| **Overall mAP50-95** | `0.4708` | **`0.5837`** | `+0.1129` |
| `deer mAP50` | `0.2203` (`9` imgs, Sambar only) | **`0.7154`** (`23` imgs, Sambar+Muntjac) | `+0.4951` |
| `wild_boar mAP50` | `0.6168` (`9` imgs) | **`0.8287`** (`23` imgs) | `+0.2119` |
| `asian_elephant mAP50` | `0.7948` (`9` imgs) | **`0.8668`** (`17` imgs) | `+0.0720` |
| `leopard mAP50` | `0.7896` (`3` imgs) | **`0.6849`** (`3` imgs) | `-0.1047` *(only `3` imgs in both)* |
| `tiger mAP50` | `0.8692` (`9` imgs) | **`0.9875`** (`17` imgs) | `+0.1183` |

---

## 5. Readiness Assessment & Limitations

- **Supported Prototype Capabilities:** Strong overall detection (`0.8166` mAP50, `0.8133` P, `6.46 ms` GPU inference) with `0/7` empty-frame false positives at `conf >= 0.25`, suitable for **controlled prototype / shadow-mode integration** at confidence thresholds around `0.40–0.55`.
- **Remaining Limitations:**
  1. `leopard` remains constrained to **`20` total Asian images (`3` test instances)** in SWG+WCS — insufficient for reliable standalone leopard generalization claims.
  2. `deer` recall (`0.4583`) remains sensitive to low-light / occluded trail-cam scenes.
  3. **Gaur** and **Sloth bear** are not trained in this 5-class model (`MODEL_NOT_CONFIGURED` / absent from weights).
  4. Application integration (`wildlife_yolov8.pt`) is NOT started yet and awaits explicit approval.
