from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.db.session import engine

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def liveness():
    return {"status": "ok", "service": "api", "environment": settings.environment}


@router.get("/ready")
async def readiness():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        db_status = "disconnected"

    try:
        import redis.asyncio as redis

        client = redis.from_url(settings.redis.url)
        try:
            await client.ping()
        finally:
            await client.aclose()
        redis_status = "connected"
    except Exception:
        redis_status = "disconnected"

    healthy = db_status == "connected" and redis_status == "connected"
    content = {
        "status": "ok" if healthy else "error",
        "service": "api",
        "database": db_status,
        "redis": redis_status,
        "backend": "sqlite" if settings.use_sqlite else "postgres",
    }
    if not healthy:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=content,
        )
    return content
