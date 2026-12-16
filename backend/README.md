# AI Video Threat Recognition — Backend

FastAPI API, SQLAlchemy models, Alembic migrations, and CV workers.

## Local database

- Default local (`ENVIRONMENT=development`, `USE_SQLITE` unset): SQLite at `data/threat_recognition.db`.
- Docker Compose sets `USE_SQLITE=false` so the API uses PostgreSQL even when `ENVIRONMENT=development`.
- Startup still calls `create_all` for empty databases. For shared/staging/production, prefer:

```bash
alembic upgrade head
python -m scripts.check_schema_drift
```

## First admin

User registration requires an existing admin. Bootstrap once on an empty DB:

```bash
python -m scripts.bootstrap_admin --email admin@example.com --password 'change-me-now'
```

## Health

- `GET /health/live` — process up
- `GET /health/ready` — database + Redis connected (HTTP 503 when not)
