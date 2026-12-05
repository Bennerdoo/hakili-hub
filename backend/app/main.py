from contextlib import asynccontextmanager
import inspect
import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Ensure workspace root is importable so `ai.*` packages resolve cleanly
ROOT_PATH = Path(__file__).resolve().parents[2]
if str(ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(ROOT_PATH))

from app.core.config import settings
from app.core.db import ensure_indexes, get_database, get_mongo_mode, ping_database
from app.core.router import router as core_router
from app.core.seed import reset_and_seed
from app.portals.advocate.router import router as advocate_router
from app.portals.legal.router import router as legal_router
from app.portals.mwananchi.router import router as mwananchi_router
from app.portals.oversight.router import router as oversight_router
from app.portals.workbench.router import router as workbench_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = get_database()
    ensure_indexes(db)
    if db["users"].count_documents({}) == 0:
        reset_and_seed()
    yield


_app_kwargs: dict = {
    "title": "Hakili-hub API",
    "description": "Independent ACC Case Management Prototype (Synthetic Data Only)",
    "version": "0.1.0",
    "lifespan": lifespan,
}
if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
    _app_kwargs["telemetry"] = {"tracing": False, "metrics": False, "logs": False, "operation_spans": False}

app = FastAPI(**_app_kwargs)

_raw_origins = os.getenv("CORS_ORIGINS") or settings.cors_origins
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(core_router)
app.include_router(workbench_router)
app.include_router(mwananchi_router)
app.include_router(oversight_router)
app.include_router(advocate_router)
app.include_router(legal_router)


@app.get("/health")
def root_health():
    return {
        "service": "hakili-hub",
        "status": "ok",
        "database": "mongodb_atlas",
        "mongodb_mode": get_mongo_mode(),
        "db_ok": ping_database(),
    }
