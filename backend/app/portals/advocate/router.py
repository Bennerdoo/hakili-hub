from fastapi import APIRouter

router = APIRouter(prefix="/api/advocate", tags=["advocate (Cyprian)"])


@router.get("/health")
def advocate_health():
    return {"portal": "advocate", "owner": "Cyprian", "status": "stub"}
