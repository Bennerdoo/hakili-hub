# Hakili-hub

> Independent prototype for Advocates Complaints Commission (ACC) case management — synthetic data only.

## Architecture & Team Ownership
See [team/README.md](team/README.md) for the vertical-slice split between **Benard** (Shared Core + Officer Workbench), **Moses** (Mwananchi Portal + Oversight View), and **Cyprian** (Advocate Portal + Legal Assistant + Benchmark & Pitch).

## Quick Start (Local — Windows / macOS / Linux)

Hakili-hub uses **MongoDB Atlas** (`pymongo` with `ServerApi("1")` + TLS) and local immutable evidence storage (`backend/storage/`). Set `MONGODB_URI` in `.env` to your Atlas cluster string (`mongodb+srv://...`); if `MONGODB_URI` is left blank during offline testing, the backend automatically uses an in-memory `mongomock` fallback and auto-seeds on startup.

### AI Providers (MsingiAI Voice + OpenAI & Gemini LLMs)
Copy `.env.example` to `.env` and add keys when ready:
- **Voice:** `MSINGI_API_KEY` (MsingiAI Sauti ASR/TTS in `ai/voice/msingi.py`)
- **LLMs:** `OPENAI_API_KEY` and/or `GEMINI_API_KEY` (OpenAI + Google Gemini in `ai/gateway.py` with automatic failover and PII redaction)
- **Bounded Super Agents:** `ai/super_agents/` orchestrate multi-step workflows (e.g., Case Super Agent in Officer Workbench) while remaining strictly proposal-only. Without external API keys, local deterministic fallbacks run cleanly.

### 1. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
set PYTHONPATH=..;.           # macOS/Linux: export PYTHONPATH=..:.
python -m app.core.seed --reset
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Or on Windows PowerShell from the repo root:
```powershell
.\scripts\seed.ps1
.\scripts\test.ps1
```

### 2. Independent Frontends (`frontends/`)
Each portal is an independent Vite + React + TypeScript app sharing `@hakili/shared`:
- **Officer Workbench (`:5173`):** `frontends/workbench/` (Benard)
- **Mwananchi Portal (`:5174`):** `frontends/mwananchi/` (Moses)
- **Oversight View (`:5175`):** `frontends/oversight/` (Moses)
- **Advocate Portal (`:5176`):** `frontends/advocate/` (Cyprian; plus `frontends/legal-widgets/`)

```powershell
cd frontends
npm install
npm run dev:workbench      # or run: .\scripts\dev.ps1 -AllPortals from repo root
```
Open `http://localhost:5173` (Workbench), `5174` (Mwananchi), `5175` (Oversight), or `5176` (Advocate). Because each portal runs on its own origin, four roles can stay signed in simultaneously in four browser tabs.

Use the header **Active User** switcher to test roles:
- `registry1` (Registry): Queue, Simulated LSK lookup, Conflict-of-Interest block (`counsel1` blocked; `counsel2` cleared).
- `counsel2` (Investigating Counsel): Case Portrait, Evidence & Extraction click-to-source, Funds Reconciliation (`HKH-2026-0002` -> KES 550,000 unexplained), IHADR settlement & ADT referral bundle (`HKH-2026-0005`).
- Header controls include **EN / SW**, **AI: ON / OFF** fallback toggle, and **Reset Demo Seed**.

## Quick Start (Docker Compose — MongoDB Atlas + MinIO + Redis)
```bash
cp .env.example .env   # set MONGODB_URI=mongodb+srv://...
docker compose up --build
```
*(To run a local Mongo container instead of Atlas, use `docker compose --profile local-mongo up --build`.)*
- Backend API & Swagger: `http://localhost:8000/docs`
- Independent Portal Apps: Workbench `:5173`, Mwananchi `:5174`, Oversight `:5175`, Advocate `:5176`
- MinIO Console: `http://localhost:9001` (`minioadmin` / `minioadmin`)

## Running Tests
```powershell
.\scripts\test.ps1
```
Tests verify:
- AI actors cannot change case status (`transition()`).
- Full manual lifecycle works with `AI_ENABLED=false`.
- Zero unauthorized transitions and zero cross-case reads.
- Conflict-of-interest assignment block & hash-chained audit tamper detection.
- Deterministic Funds Reconciliation (`850,000 - 200,000 - 100,000 = 550,000`), duplicate receipt deduplication, and prompt-injection PDF quarantine.
- Settlement default flag and referral bundle ZIP export with SHA-256 index + draft s106B certificate.
