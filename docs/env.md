# Environment matrix

Versions this repository was actually exercised against:

| Component | Version used | Notes |
| --- | --- | --- |
| Python | 3.11.9 | 3.11+ required (PEP 604 unions) |
| FastAPI | 0.165.2 | pinned in requirements.txt |
| SQLAlchemy | 2.1.10 | 2.x API only |
| Alembic | 1.20.1 | migrations 0001 -> 0008 |
| Pydantic | 2.14.4 | request/response models; USCC is validated in the entry route, not here |
| PostgreSQL | 16.16 | production and acceptance target; SQLite is offline-unit-test only |
| pg_trgm | 1.6 | available on the test cluster; this schema does not require it |
| psycopg | 3.3.9 (binary) | PostgreSQL driver |
| pytest / httpx | 8.4.2 / 0.28.1 | test-only, pinned in requirements-dev.txt |

## Runtime configuration

All configuration comes from environment variables; there is no default key.

| Variable | Required | Meaning |
| --- | --- | --- |
| DATABASE_URL | production | SQLAlchemy URL; default is a PostgreSQL 16 placeholder, override before start |
| TEST_SQLITE_URL | offline tests only | explicit SQLite URL; bare pytest falls back to in-memory SQLite when unset |
| REF_ORG_ID / REF_SITE_ID | seed | org/site UUID attached to seeded actors |
| APP_ACTOR_KEYS | seed only | JSON object actor_id -> secret (or {role, secret}); seed_actors.py refuses to run without it |
| APP_ACTOR_SECRET / APP_ACTOR_KEY_ID | CLI only | used by scripts/sign_request.py; never committed |
| REMINDER_WINDOW_DAYS | optional | agreement reminder window, default 30 |

Signing keys live in `ref_actor_key`; rotate with `scripts/rotate_actor_key.py --actor X`
and purge nonces with `scripts/purge_nonces.py` (cron every 10 minutes is enough).
Agreement rows carry an integer `version`; `PUT .../agreement` increments it, and
`POST .../terminate` accepts `agreement_version` to reject stale writers with 409.

## Offline path (no database)

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt
python scripts/verify_uscc_offline.py
set TEST_SQLITE_URL=sqlite+pysqlite://
python -m pytest tests -q
```

SQLite is never the runtime default: production and acceptance always use
PostgreSQL 16.16 through `DATABASE_URL`. For tests, a bare `pytest -q` with no
`TEST_DATABASE_URL` and no `TEST_SQLITE_URL` falls back to an in-memory SQLite
database and prints one notice; explicit `TEST_SQLITE_URL` uses that SQLite URL.
Setting `TEST_DATABASE_URL` runs the same suite on PostgreSQL; the schema must
already be migrated (`alembic upgrade head`).

## PostgreSQL path

```bash
python -m alembic upgrade head
DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db python -m uvicorn app.main:app --port 8000
```

An optional `docker-compose.yml` starts PostgreSQL 16 on port 5432 for local
tests only. Do not use its password outside a developer machine.
