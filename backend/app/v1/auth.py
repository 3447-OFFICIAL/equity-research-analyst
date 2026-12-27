import secrets
from datetime import timedelta
from typing import Annotated

import redis.asyncio as redis
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel

from backend.core.config import settings
from backend.core.rate_limit import RateLimiter
from backend.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    DbSession,
    create_access_token,
    get_current_active_user,
    verify_password,
)
from backend.models.report import Report
from backend.models.user import User

router = APIRouter()


class WsTicketRequest(BaseModel):
    task_id: str


@router.post("/login", dependencies=[Depends(RateLimiter(times=5, seconds=60))])
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> dict[str, object]:
    user = db.query(User).filter(User.email == form_data.username.strip().lower()).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user")

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email, "role": user.role}, expires_delta=access_token_expires
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "role": user.role},
    }


@router.get("/me", dependencies=[Depends(RateLimiter(times=30, seconds=60))])
async def get_me(
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> dict[str, object]:
    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
        "is_active": current_user.is_active,
    }


@router.post("/ws-ticket", dependencies=[Depends(RateLimiter(times=30, seconds=60))])
async def create_ws_ticket(
    body: WsTicketRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: DbSession,
) -> dict[str, object]:
    """Issue a short-lived, single-use opaque ticket for WebSocket progress streaming.

    Avoids putting raw JWT bearer tokens in WebSocket query strings (which leak into access logs).
    """
    report = db.query(Report).filter(Report.task_id == body.task_id).first()
    if report is None or (report.user_id != current_user.id and current_user.role != "admin"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report task not found")

    ticket = secrets.token_urlsafe(24)
    redis_client = redis.from_url(settings.celery_broker_url, decode_responses=True)
    try:
        await redis_client.set(
            f"ws_ticket:{ticket}",
            f"{current_user.id}:{body.task_id}",
            ex=settings.ws_ticket_ttl_seconds,
        )
    finally:
        await redis_client.aclose()
    return {"ticket": ticket, "expires_in": settings.ws_ticket_ttl_seconds}
