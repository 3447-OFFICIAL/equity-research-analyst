import asyncio
import json
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.app.routes import api_router
from backend.core.config import settings
from backend.core.logger import get_logger, setup_logging
from backend.core.rate_limit import close_rate_limiter, init_rate_limiter
from backend.database.session import SessionLocal
from backend.models.report import Report

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info("api_starting")
    redis_conn = redis.from_url(
        settings.celery_broker_url, encoding="utf-8", decode_responses=True
    )
    init_rate_limiter(redis_conn)
    yield
    close_rate_limiter()
    await redis_conn.aclose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI Equity Research Analyst API",
        version="0.1.0",
        description=(
            "Research automation API for SEC 10-K filings, cited RAG, "
            "multi-agent debate, valuation, and PDF reports."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    app.include_router(api_router)

    @app.websocket("/ws/reports/stream/{task_id}")
    async def websocket_endpoint(websocket: WebSocket, task_id: str, ticket: str = ""):
        if not ticket:
            await websocket.close(code=1008)
            return

        redis_conn = redis.from_url(settings.celery_broker_url, decode_responses=True)
        pubsub = None
        try:
            ticket_value = await redis_conn.getdel(f"ws_ticket:{ticket}")
            if not ticket_value or not ticket_value.endswith(f":{task_id}"):
                await websocket.close(code=1008)
                return

            await websocket.accept()

            # Immediately send terminal state if the task already finished.
            db = SessionLocal()
            try:
                report = db.query(Report).filter(Report.task_id == task_id).first()
                if report and report.status == "SUCCESS":
                    await websocket.send_json(
                        {
                            "task_id": task_id,
                            "status": "completed",
                            "current_agent": "Report ready",
                            "progress": 100,
                        }
                    )
                    return
                if report and report.status == "FAILURE":
                    await websocket.send_json(
                        {
                            "task_id": task_id,
                            "status": "failed",
                            "current_agent": report.error_message or "Report generation failed",
                            "progress": 100,
                        }
                    )
                    return
            finally:
                db.close()

            pubsub = redis_conn.pubsub()
            await pubsub.subscribe(f"report_progress:{task_id}")

            while True:
                message = await asyncio.wait_for(
                    pubsub.get_message(ignore_subscribe_messages=True, timeout=15.0),
                    timeout=20.0,
                )
                if message and message.get("type") == "message":
                    data = json.loads(message["data"])
                    await websocket.send_json(data)
                    if data.get("status") in {"completed", "failed"}:
                        break
                else:
                    await websocket.send_json({"task_id": task_id, "status": "heartbeat"})
        except TimeoutError:
            await websocket.close(code=1000)
        except WebSocketDisconnect:
            pass
        finally:
            if pubsub is not None:
                await pubsub.unsubscribe(f"report_progress:{task_id}")
                await pubsub.aclose()
            await redis_conn.aclose()

    return app


app = create_app()
