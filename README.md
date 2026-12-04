# Hakili-hub

> Independent prototype for Advocates Complaints Commission (ACC) case management — synthetic data only.

## Architecture & Team Ownership
See [team/README.md](team/README.md) for the vertical-slice split between **Benard** (Shared Core + Officer Workbench), **Moses** (Mwananchi Portal + Oversight View), and **Cyprian** (Advocate Portal + Legal Assistant + Benchmark & Pitch).

## Quick Start (Local — Windows / macOS / Linux, Zero External Services)

By default, Hakili-hub runs locally using SQLite (`backend/hakili_hub.db`) and local immutable evidence storage (`backend/storage/`).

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
alembic upgrade head
python -m app.core.seed --reset
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Or on Windows PowerShell from the repo root:
```powershell
.\scripts\seed.ps1
.\scripts\test.ps1
```

### 2. Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

Use the header **Active User** switcher to test roles:
- `registry1` (Registry): Queue, Simulated LSK lookup, Conflict-of-Interest block (`counsel1` blocked; `counsel2` cleared).
- `counsel2` (Investigating Counsel): Case Portrait, Evidence & Extraction click-to-source, Funds Reconciliation (`HKH-2026-0002` -> KES 550,000 unexplained), IHADR settlement & ADT referral bundle (`HKH-2026-0005`).
- Header controls include **EN / SW**, **AI: ON / OFF** fallback toggle, and **Reset Demo Seed**.

## Quick Start (Docker Compose — PostgreSQL + pgvector, MinIO, Redis)
```bash
cp .env.example .env
docker compose up --build
```
- Backend API & Swagger: `http://localhost:8000/docs`
- Frontend: `http://localhost:5173`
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
