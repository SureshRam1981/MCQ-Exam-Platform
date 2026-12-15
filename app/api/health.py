from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, str]:
    """Process is up (liveness probe). Does not touch dependencies."""
    return {"status": "alive"}


@router.get("/health")
@router.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    """Instance can serve traffic (readiness probe / load-balancer check)."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        return JSONResponse(status_code=503, content={"status": "unavailable",
                                                      "database": "unavailable"})
    return {"status": "healthy", "database": "available"}
