from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import admin_channels, ref_channels
from .redaction import redact_headers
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
        logger.info(
            "request method=%s path=%s status=%s actor_id=%s key_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            safe.get("x-actor-id"),
            safe.get("x-actor-key-id"),
        )
        return response

    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(ref_channels.router)
    app.include_router(admin_channels.router)
    return app


app = create_app()
