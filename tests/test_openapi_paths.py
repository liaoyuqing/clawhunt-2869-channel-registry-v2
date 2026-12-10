from __future__ import annotations

from app.main import app


def test_apply_endpoint_path() -> None:
    paths = app.openapi()["paths"]
    assert "/api/ref/channels/apply" in paths
    assert "/api/ref/channels" not in paths
