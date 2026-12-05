import os
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pymongo.database import Database

from app.core.auth import (
    Actor,
    create_access_token,
    get_current_user,
    require_roles,
    verify_password,
)
from app.core.config import settings
from app.core.db import get_db, get_mongo_mode
from app.core.models import UserAccount
from app.core.services import is_ai_enabled, set_ai_enabled, verify_audit_chain


router = APIRouter(prefix="/api", tags=["core"])


class LoginRequest(BaseModel):
    username: str
    password: str


class DemoSwitchRequest(BaseModel):
    username: str


class AiToggleRequest(BaseModel):
    enabled: bool


def _user_out(user: UserAccount) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "firm_affiliation": user.firm_affiliation,
        "lsk_admission_no": user.lsk_admission_no,
    }


@router.post("/auth/login")
def login(body: LoginRequest, db: Database = Depends(get_db)):
    doc = db["users"].find_one({"username": body.username})
    if doc is None or not verify_password(body.password, doc["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    user = UserAccount.from_doc(doc)
    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _user_out(user)}


@router.post("/auth/demo-switch")
def demo_switch(body: DemoSwitchRequest, db: Database = Depends(get_db)):
    doc = db["users"].find_one({"username": body.username})
    if doc is None:
        raise HTTPException(status_code=404, detail="Demo user not found.")
    user = UserAccount.from_doc(doc)
    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _user_out(user)}


@router.get("/auth/demo-users")
def list_demo_users(db: Database = Depends(get_db)):
    docs = list(db["users"].find().sort([("role", 1), ("username", 1)]))
    return [_user_out(UserAccount.from_doc(d)) for d in docs]


@router.get("/auth/me")
def me(user: UserAccount = Depends(get_current_user)):
    return _user_out(user)


@router.get("/config")
def get_config(db: Database = Depends(get_db)):
    return {
        "app_name": "Hakili-hub",
        "database": "mongodb_atlas",
        "mongodb_mode": get_mongo_mode(),
        "storage_backend": os.getenv("STORAGE_BACKEND") or settings.storage_backend,
        "ai_enabled": is_ai_enabled(db),
        "llm_provider": settings.llm_provider,
        "llm_primary_provider": settings.llm_primary_provider,
        "openai_configured": bool(settings.openai_api_key.strip()),
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "msingi_configured": bool(settings.msingi_api_key.strip()),
        "voice_provider": "msingiai-sauti",
        "super_agents_enabled": True,
        "prototype_notice": "Independent prototype — synthetic data only.",
    }


@router.post("/admin/ai-toggle")
def toggle_ai(
    body: AiToggleRequest,
    user: UserAccount = Depends(require_roles("admin", "registry", "counsel", "leadership")),
    db: Database = Depends(get_db),
):
    enabled = set_ai_enabled(db, body.enabled, Actor(id=user.id, role=user.role, username=user.username))
    return {"ai_enabled": enabled}


@router.post("/admin/reset-seed")
def reset_seed_endpoint(
    user: UserAccount = Depends(require_roles("admin", "registry", "counsel", "leadership")),
):
    from app.core.seed import reset_and_seed

    summary = reset_and_seed()
    return {"status": "reset_complete", **summary}


@router.get("/audit/verify")
def verify_audit(
    user: UserAccount = Depends(require_roles("admin", "auditor", "leadership", "counsel", "registry")),
    db: Database = Depends(get_db),
):
    return verify_audit_chain(db)


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    user: UserAccount = Depends(require_roles("admin", "registry", "counsel", "ihadr_officer", "prosecutor", "complainant")),
    db: Database = Depends(get_db),
):
    job = db["jobs"].find_one({"id": job_id})
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {
        "id": job["id"],
        "kind": job["kind"],
        "case_id": job.get("case_id"),
        "status": job["status"],
        "result": job.get("result"),
        "error": job.get("error"),
        "created_at": job["created_at"].isoformat(),
        "updated_at": job["updated_at"].isoformat(),
    }
