from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .api import admin_channels, ref_channels
from sqlalchemy import update
from sqlalchemy.orm import Session

from .db import get_engine
from .redaction import redact_headers
from .models import ActorNonce
from .security import ReplayResponse
from .services.errors import DomainError

logger = logging.getLogger("app.request")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Member Space Channel Registry",
        version="1.0.0",
        description="Channel registration, qualification review and agreement management.",
    )

    @app.middleware("http")
    async def _log_request(request: Request, call_next):
        # Redact first: a secret must not be formatted even if logging later fails.
        safe = redact_headers(request.headers)
        response = await call_next(request)
        signature = getattr(request.state, "replay_signature", None)
        if request.method == "POST" and signature is not None:
            body = b"".join([chunk async for chunk in response.body_iterator])
            with Session(getattr(request.state, "replay_bind", get_engine())) as replay_session:
                values: dict[str, object] = {"response_status": response.status_code}
                if 200 <= response.status_code < 300:
                    values["response_body"] = body.decode("utf-8", "replace")
                else:
                    values["response_body"] = None
                replay_session.execute(
                    update(ActorNonce)
                    .where(ActorNonce.signature == signature)
                    .values(**values)
                )
                replay_session.commit()
            response = Response(
                content=body,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.media_type,
            )
        logger.info(
            "request method=%s path=%s status=%s actor_id=%s key_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            safe.get("x-actor-id"),
            safe.get("x-actor-key-id"),
        )
        return response

    @app.exception_handler(ReplayResponse)
    async def _replayed(request: Request, exc: ReplayResponse) -> Response:
        return Response(
            content=exc.body,
            status_code=exc.status_code,
            media_type="application/json",
            headers={"X-Idempotent-Replay": "true"},
        )

    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        content: dict[str, object] = {"detail": exc.message, "code": exc.code}
        index = getattr(exc, "index", None)
        if index is not None:
            content["index"] = index
        for key, value in getattr(exc, "extra", {}).items():
            content[key] = value
        return JSONResponse(
            status_code=exc.status_code,
            content=content,
        )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(ref_channels.router)
    app.include_router(admin_channels.router)
    return app


app = create_app()
