import redis.asyncio as redis
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from backend.core.config import settings
from backend.database.session import engine

router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def readiness_check() -> dict[str, str]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc

    client = redis.from_url(settings.celery_broker_url, decode_responses=True)
    try:
        await client.ping()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis unavailable",
        ) from exc
    finally:
        await client.aclose()

    return {"status": "ready", "database": "ok", "redis": "ok"}
