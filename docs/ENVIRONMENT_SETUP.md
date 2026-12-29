# BLOCKTRACE AI — Solo-Developer Environment Setup

This guide covers repeatable local setup and operations for BLOCKTRACE AI on Windows (PowerShell).

---

## 1. Prerequisites

| Tool | Required For | Notes |
| --- | --- | --- |
| Git | Version control | Installed (`2.55.0`) |
| Python 3.12 + `uv` | Backend & domain packages | Installed (`Python 3.12.10`, `uv 0.13.12`) |
| Node.js `>= 22` + `pnpm` | Frontend monorepo | Installed (`v24.21.0`, `pnpm 12.31.0`) |
| Docker Desktop (with WSL2) | Local PostgreSQL, Redis, MinIO | **Not currently installed on this workstation** |

## 2. Python Setup

```powershell
uv sync --dev
```

Verify tools:

```powershell
uv run ruff check .
uv run mypy apps services
uv run pytest
```

## 3. Node.js and pnpm Setup

```powershell
pnpm install
```

Verify tools:

```powershell
pnpm typecheck
pnpm lint
```

## 4. Environment Configuration

Copy the template (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Fill in strong local-only passwords for `POSTGRES_PASSWORD`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, and update `DATABASE_URL` to match. Generate `SECRET_KEY`:

```powershell
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Optional API keys (`ALCHEMY_API_KEY`, `ETHERSCAN_API_KEY`, `BLOCKCHAIR_API_KEY`, `LLM_API_KEY`) can remain blank until provider integrations begin. **Never place cryptocurrency private keys or seed phrases in `.env`.**

## 5. Docker Infrastructure Setup

Once Docker Desktop (WSL2) is installed:

```powershell
# Start PostgreSQL, Redis, and MinIO in the background
docker compose --env-file .env -f infrastructure/docker/docker-compose.yml up -d

# Inspect container status and health checks
docker compose --env-file .env -f infrastructure/docker/docker-compose.yml ps

# Tail logs
docker compose --env-file .env -f infrastructure/docker/docker-compose.yml logs -f

# Stop containers (preserves persistent volumes)
docker compose --env-file .env -f infrastructure/docker/docker-compose.yml down
```

Note: Ports bind to `127.0.0.1` only (`5432` Postgres, `6379` Redis, `9000` MinIO S3 API, `9001` MinIO Console).

## 6. Database Initialization

Wait until `postgres` reports `healthy` in `docker compose ps`. Then confirm connectivity via the backend `/ready` endpoint (Section 8).

## 7. Migration Commands

When schema migrations are added (Phase 02+):

```powershell
# Check current revision
uv run alembic -c apps/api/alembic.ini current

# Apply all migrations
uv run alembic -c apps/api/alembic.ini upgrade head

# Generate a new migration after model changes
uv run alembic -c apps/api/alembic.ini revision --autogenerate -m "describe_change"
```

## 8. Backend Startup

```powershell
pnpm dev:api
```

- Liveness check: `http://127.0.0.1:8000/health` (confirms process is alive).
- Readiness check: `http://127.0.0.1:8000/ready` (returns HTTP `503` if any required dependency is unconfigured or unavailable; returns `200` when ready).
- OpenAPI docs (non-production only): `http://127.0.0.1:8000/docs`.

## 9. Frontend Startup

```powershell
pnpm dev:web
```

Opens at `http://localhost:3000`.

## 10. Testing Commands

```powershell
pnpm check:all      # Runs ESLint, TS typecheck, Ruff lint, mypy, and pytest
pnpm test:py        # Runs pytest only
uv run ruff format --check .
```

## 11. Troubleshooting

- **`/ready` returns HTTP `503`:** Expected when `DATABASE_URL` is unset or PostgreSQL is not running. Check `.env` and `docker compose ps`.
- **Redis / MinIO disabled locally:** Keep `REDIS_ENABLED=false` and `S3_ENABLED=false` while Docker is unavailable. They are reported honestly as `disabled` (`required: false`) in `/ready`.
- **`S3_SECURE` validation error in production:** Production mode requires `S3_SECURE=true`, strong `SECRET_KEY`, `APP_DEBUG=false`, `DATABASE_URL`, and no wildcard CORS origins.
- **Docker commands not recognized:** Install Docker Desktop with WSL2 backend, or provision managed dev PostgreSQL/Redis/S3 services.

## 12. Safe Infrastructure Reset

Containers never delete persistent volumes on `down`. To **intentionally wipe local development data** (PostgreSQL, Redis, MinIO volumes):

```powershell
docker compose --env-file .env -f infrastructure/docker/docker-compose.yml down -v
```

Never run `-v` against staging, production, or any environment holding real investigation evidence.
