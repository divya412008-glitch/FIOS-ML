# ForestVigil AI – Final Submission Deliverables

This folder contains the complete project documentation, presentation deck, technical diagrams, and live demonstration guide for **ForestVigil AI – Intelligent Forest Surveillance and Emergency Detection System**.

## Included Files

| File | Description |
| :--- | :--- |
| [PROJECT_REPORT.md](PROJECT_REPORT.md) | Complete project report covering abstract, problem statement, objectives, architecture, 5 modules, dataset curation, YOLOv8n training/evaluation, database/API design, RBAC security, testing results, and limitations. |
| [ForestVigil_AI_Presentation.pptx](ForestVigil_AI_Presentation.pptx) | 14-slide PowerPoint presentation formatted for internship/project evaluation, embedding architecture/workflow diagrams and genuine YOLOv8n held-out evaluation plots. |
| [DEMONSTRATION_GUIDE.md](DEMONSTRATION_GUIDE.md) | Step-by-step live demo script covering startup, login, all 5 modules, officer verification, alerts, map, and honest limitations. |
| [diagrams/DIAGRAMS.md](diagrams/DIAGRAMS.md) | Diagram index and Mermaid definitions for all 4 system diagrams. |
| [diagrams/01_system_architecture.png](diagrams/01_system_architecture.png) | System architecture diagram (React SPA + FastAPI + Isolated Python 3.11 ML Worker + External APIs). |
| [diagrams/02_end_to_end_data_flow.png](diagrams/02_end_to_end_data_flow.png) | End-to-end 5-module data flow diagram. |
| [diagrams/03_wildlife_ai_verification_workflow.png](diagrams/03_wildlife_ai_verification_workflow.png) | Wildlife AI detection and officer verification workflow diagram. |
| [diagrams/04_database_er_overview.png](diagrams/04_database_er_overview.png) | 13-table database Entity-Relationship overview derived from `backend/app/models/entities.py`. |

## Notes on Screenshots & Verification
- **Slide 11** of `ForestVigil_AI_Presentation.pptx` is intentionally marked as a placeholder for genuine application UI screenshots, because live Chrome DevTools browser automation was unavailable during the final QA pass. Capture screenshots while running the live demo (`http://127.0.0.1:5173`) and insert them into Slide 11 before presenting.
- All metrics, dataset counts, and test results in these documents come directly from verified project runs (`9/9` backend pytest passed, `npm run build` passed, `0.8166` mAP50 on `90` held-out test images, `5.9s` cold / `0.26s` warm wildlife worker inference).
- No application source code, datasets, model weights, database records, or `.env` files were modified when creating these deliverables.
