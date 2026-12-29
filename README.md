# BLOCKTRACE AI

**SIH Problem Statement SIH26183:** *Real-Time Identification of Fraud-Linked Cryptocurrency Exchanges from Victim-Reported Suspect Wallet Addresses through Automated Blockchain Analytics.*

> **Current Status:** Phase 01 — Architecture & Repository Foundation.
> Domain modules (case intake, multi-chain analytics, tracing, exchange attribution, AI orchestration, evidence vault, and reporting) are **not implemented yet**. No live blockchain data or dashboard metrics are displayed.

---

## Technology Stack

- **Frontend:** Next.js App Router, React 19, TypeScript (strict), Tailwind CSS, `pnpm` + Turborepo
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, `httpx`, `uv`
- **Graph Analytics:** NetworkX (initial bounded subgraph analysis)
- **Data & Infrastructure (prepared):** PostgreSQL, Redis, MinIO (S3-compatible object storage), Docker Compose
- **Quality & Security:** ESLint, Ruff, mypy (strict), `tsc --noEmit`, pytest

## Repository Structure

```text
apps/
  web/                # Next.js frontend shell (@blocktrace/web)
  api/                # Single deployable FastAPI modular monolith
packages/
  configuration/      # Shared strict TypeScript configs
  shared-types/       # Shared TS enums and API response contracts
  ui/                 # Shared UI metadata/tokens foundation
services/             # Domain boundary packages (not microservices)
  blockchain/         # EVM & Bitcoin UTXO adapter contracts
  tracing/            # Fund tracing & graph analytics boundary
  attribution/        # Exchange attribution boundary
  intelligence/       # Wallet, tx, risk & cross-case intelligence boundary
  ai_orchestration/   # LLM orchestration & tool-calling boundary
  evidence/           # SHA-256 vault & chain-of-custody boundary
  reporting/          # Forensic reporting & replay boundary
infrastructure/
  docker/             # Prepared docker-compose.yml (Postgres, Redis, MinIO)
  deployment/         # Future deployment manifests
tests/                # Future integration and e2e test suites
docs/                 # Audit, architecture, engineering standards, reports
scripts/              # Future maintenance/dev scripts
```

## Documentation

- [Repository Audit (Phase 01 — Prompt 01)](docs/REPOSITORY_AUDIT.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Engineering Standards & Definition of Done](docs/ENGINEERING_STANDARDS.md)

## Initial Setup

### Prerequisites

- Node.js `>= 22` and `pnpm`
- Python `3.12` and `uv`
- Docker Desktop (WSL2) for local PostgreSQL, Redis, and MinIO *(optional during Phase 01; required once persistence/worker modules begin)*

### Environment Configuration

Copy the template without committing real secrets:

```powershell
Copy-Item .env.example .env
```

Never place real credentials, cryptocurrency private keys, or seed phrases in `.env` or source files.

### Install Dependencies

```powershell
pnpm install
uv sync --dev
```

## Development & Verification Commands

| Command | Purpose |
| --- | --- |
| `pnpm dev:web` | Start Next.js frontend on `http://localhost:3000` |
| `pnpm dev:api` | Start FastAPI backend on `http://localhost:8000` |
| `pnpm lint` | Run workspace ESLint checks |
| `pnpm typecheck` | Run TypeScript strict type-checking |
| `pnpm lint:py` | Run Ruff linter across Python code |
| `pnpm format:py` | Check Ruff formatting |
| `pnpm typecheck:py` | Run mypy strict type-checking |
| `pnpm test:py` | Run pytest suite |
| `pnpm check:all` | Run all configured JS + Python checks |
