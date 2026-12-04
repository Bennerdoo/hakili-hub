from fastapi import APIRouter

router = APIRouter(prefix="/api/legal", tags=["legal (Cyprian)"])


@router.get("/health")
def legal_health():
    return {"portal": "legal", "owner": "Cyprian", "status": "stub"}
