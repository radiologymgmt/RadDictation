# RadScribe Platform

**Real-Time 2×2 Viewport Marking Capture, Longitudinal Prior Indexing & Dictation Platform**  
*Strictly Non-SaMD Clinical Workflow Documentation & Administrative Transcription Support*

## Non-SaMD Regulatory Boundary
RadScribe is engineered strictly outside FDA Software as a Medical Device (SaMD) classification (21st Century Cures Act Section 3060 / MDDS & administrative CDS rules):
1. **Passive Scribe & Indexer Only** — captures, parses, normalizes, and organizes markings/text explicitly created by the human radiologist.
2. **No Autonomous Image Interpretation** — zero CADe, zero CADx, zero unprompted diagnostic impressions from unannotated pixels.
3. **No Synthetic Calipers/Contours** — never generates machine-drawn ROIs or segmentations on diagnostic images.
4. **Human-in-the-Loop QA & Verification Only** — transcription QA compares dictated text against user-drawn markings; AI-extracted flattened prior markings require explicit human sign-off (`verified_by`, `verified_at`) before linking.

## Architecture Overview
- **Dual-Path Latency (`<150ms` local P95 + `$0.00` idle cloud):** `workstation-agent` streams structured JSON events over local loopback WebSocket (`ws://127.0.0.1:8765`) directly to `apps/web`, while asynchronously mirroring to `cloud-orchestrator` on Cloud Run (`min_instances = 0`).
- **Fail-Closed AI Kill-Switch:** Cloud AI endpoints check `ai_enabled && now < ai_enabled_until` from Firestore `system_config/runtime_flags`. When OFF or expired, zero outbound calls are made to Vertex AI or Speech-to-Text V2.

## Monorepo Layout
- `packages/event-schemas/` — Canonical Pydantic v2 schemas + automated JSON Schema & TypeScript/Zod codegen
- `seeds/` — Default `CT_CAP` template, modality configs, `runtime_flags`, normalized 2×2 calibration profile, and Demo Case 01
- `apps/cloud-orchestrator/` — Stateless FastAPI service (JWT/RBAC, fail-closed AI guard, DICOM SR/GSPS parser, longitudinal math, bidirectional voice binding, QA engine)
- `apps/workstation-agent/` — Python desktop capture daemon (DXGI/ScreenCaptureKit/ReplayCapturer, `IDLE -> ACTIVE -> SETTLED` state machine, HSV overlay masking, 2× Lanczos RapidOCR, loopback WS)
- `apps/web/` — Unified Next.js 15+ App Router application with `/(admin)` and `/(dictation)` route groups (TipTap structured editor, client-side DICOM PS3.15 De-ID)
- `apps/mock-pacs/` — Interactive 2×2 PACS simulator & deterministic frame generator for local development and CI
- `infra/firebase/` — Firestore Security Rules (RBAC + append-only `audit_logs`) & composite indexes
- `infra/terraform/` — GCP Cloud Run, Firestore, GCS, Healthcare API, Identity Platform, Secret Manager, Cloud Scheduler & Billing Budget Alerts

## Local Quickstart (`$0.00` Cloud Cost)
1. Copy `.env.example` to `.env`.
2. Start local emulators and services:
   ```bash
   docker compose up --build
   ```
3. Or run services natively for development:
   - Schema codegen: `python packages/event-schemas/scripts/generate_schemas.py`
   - Cloud Orchestrator: `uvicorn radscribe_orchestrator.main:app --reload --port 8000`
   - Web App: `npm run dev --workspace=apps/web`
   - Mock 2×2 PACS: `npm run dev --workspace=apps/mock-pacs`
   - Workstation Agent (replay demo): `python -m radscribe_agent.main --replay`
