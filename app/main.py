from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import admin_channels, ref_channels
from .services.errors import DomainError


def create_app() -> FastAPI:
    app = FastAPI(
        title="Member Space Channel Registry",
        version="1.0.0",
        description="Channel registration, qualification review and agreement management.",
    )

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
