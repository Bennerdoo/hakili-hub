import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.core.config import settings
from app.core.db import get_db
from app.core.models import UserAccount


ALL_ROLES = {
    "complainant",
    "registry",
    "counsel",
    "ihadr_officer",
    "prosecutor",
    "advocate",
    "leadership",
    "auditor",
    "admin",
}

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class Actor:
    id: str | None
    role: str
    username: str = "system"


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_access_token(user: UserAccount) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Database = Depends(get_db),
) -> UserAccount:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {exc}") from exc

    user_id = payload.get("sub")
    doc = db["users"].find_one({"id": user_id})
    if doc is None or not doc.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")
    return UserAccount.from_doc(doc)


def require_roles(*roles: str):
    allowed = set(roles)

    def _dependency(user: UserAccount = Depends(get_current_user)) -> UserAccount:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not permitted for this action.",
            )
        return user

    return _dependency


def assert_case_access(user: UserAccount, case: dict, db: Database, write: bool = False) -> None:
    """Enforce case-level access control across all roles."""
    if user.role == "admin":
        return
    if user.role in {"leadership", "auditor"}:
        if write:
            raise HTTPException(status_code=403, detail="Oversight roles have read-only access.")
        return
    if user.role == "registry":
        return
    if user.role in {"counsel", "ihadr_officer", "prosecutor"}:
        if case.get("owner_id") != user.id:
            raise HTTPException(
                status_code=403,
                detail="Cross-case read blocked: this case is not assigned to you.",
            )
        return
    if user.role == "complainant":
        if case.get("created_by_id") != user.id:
            raise HTTPException(status_code=403, detail="Complainants may only access their own cases.")
        return
    if user.role == "advocate":
        approved_notice = db["communications"].find_one(
            {
                "case_id": case["id"],
                "recipient_user_id": user.id,
                "status": {"$in": ["approved", "sent"]},
            }
        )
        if approved_notice is None:
            raise HTTPException(
                status_code=403,
                detail="Advocates may only view cases with an officer-approved notice addressed to them.",
            )
        return
    raise HTTPException(status_code=403, detail="Access denied.")
