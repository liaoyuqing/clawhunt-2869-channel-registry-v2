from __future__ import annotations

import os
import uuid
from dataclasses import dataclass


def _uuid_env(name: str, default: str) -> uuid.UUID:
    raw = os.getenv(name, default)
    return uuid.UUID(raw)


@dataclass(frozen=True)
class Settings:
    database_url: str
    org_id: uuid.UUID
    site_id: uuid.UUID
    reminder_window_days: int = 30


def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://USER:PASSWORD@DBHOST:5432/DBNAME",
        ),
        org_id=_uuid_env("REF_ORG_ID", "11111111-1111-1111-1111-111111111111"),
        site_id=_uuid_env("REF_SITE_ID", "22222222-2222-2222-2222-222222222222"),
        reminder_window_days=int(os.getenv("REMINDER_WINDOW_DAYS", "30")),
    )
