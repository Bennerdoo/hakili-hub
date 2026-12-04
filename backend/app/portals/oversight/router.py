from fastapi import APIRouter

router = APIRouter(prefix="/api/oversight", tags=["oversight (Moses)"])


@router.get("/health")
def oversight_health():
    return {"portal": "oversight", "owner": "Moses", "status": "stub"}
