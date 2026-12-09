# Animal Injury Classification – Dataset Audit Report

**Model Target:** `research/runs/animal_injury/` (MobileNetV3 / lightweight CNN)  
**Status:** **STOPPED AT DATASET AUDIT (NOT TRAINED)**

## Audited Candidate Datasets

1. **Existing Wildlife Dataset (`research/datasets/expanded_600/`)**
   - **Content:** 589 camera-trap images across 5 species (`deer`, `wild_boar`, `asian_elephant`, `leopard`, `tiger`) + `empty`.
   - **Verdict:** **Rejected.** Species presence does not indicate injury; using wildlife sightings as injury labels is scientifically invalid.

2. **Hugging Face – `pitochu/companion-human-care-animal-dataset`**
   - **Metadata Checked:** `classes.json`, `dataset_stats.json` (`154,140` images, `211` classes).
   - **Content:** Domestic/companion breed classes (`bird_alexandrine_parakeet`, `cat`, `dog`, `rabbit`, etc.).
   - **Verdict:** **Inadequate.** No `injured` vs `non_injured` ground-truth labels exist.

3. **Hugging Face Search (`injured animal`, `animal injury`, `animal wound`)**
   - **Result:** `0` matching public datasets on Hugging Face API.

4. **Community Roboflow Universe Datasets**
   - Require external API keys/authentication and consist primarily of unverified web-scraped stray dog/cat photos rather than clinically validated wildlife injury vs. healthy control imagery.

## Required Dataset Specification Before Training
To train a scientifically valid `MobileNetV3` animal injury classifier:
- Verified **veterinary/wildlife rescue imagery** with explicit, audited labels (e.g., `healthy` / `non_injured`, `visible_wound_or_trauma`, `snare_or_entanglement`, `limb_lameness_distress`).
- Balanced representation across target forest species (`elephant`, `deer`, `leopard`, `tiger`, `wild_boar`, etc.) with sequence/case-grouped train/val/test splits to prevent leakage.

Until such a dataset is provided, ForestVigil AI continues to handle Animal Injury Triage via **manual officer/veterinary field reports** and **protected evidence review** without fabricated AI injury predictions.
