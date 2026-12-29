# BLOCKTRACE AI — System Architecture

**Status:** Phase 01 Foundation (Architecture Established; Domain Modules Not Yet Implemented)
**Problem Statement:** SIH26183 — *Real-Time Identification of Fraud-Linked Cryptocurrency Exchanges from Victim-Reported Suspect Wallet Addresses through Automated Blockchain Analytics*

---

## 1. System Overview

BLOCKTRACE AI is designed as a **production-oriented modular monolith** monorepo. It converts victim-reported suspect cryptocurrency wallet addresses into evidence-backed investigations across EVM networks and Bitcoin, combining deterministic blockchain analytics, bounded graph tracing, explainable risk indicators, provenance-labeled AI orchestration, and tamper-evident digital evidence preservation.

**Core principle:** Keep the backend deployable as one FastAPI application with strictly separated domain packages under `services/`. Introduce independent microservices only when profiling demonstrates a concrete scaling or isolation requirement.

---

## 2. Technology Stack

| Layer | Selection | Notes |
| --- | --- | --- |
| Frontend | Next.js App Router, React 19, TypeScript (strict), Tailwind CSS | Managed with `pnpm` workspaces + Turborepo |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, `httpx` | Managed with `uv` (`pyproject.toml` + `uv.lock`) |
| Data & Infra | PostgreSQL, Redis, S3-compatible object storage (MinIO local dev) | Docker Compose template prepared in `infrastructure/docker/` |
| Graph Analytics | NetworkX (bounded in-memory subgraphs) | PostgreSQL remains the canonical store initially |
| Quality & Security | ESLint, Ruff, mypy (strict), `tsc --noEmit`, pytest | Automated checks enforced at root level |

---

## 3. Repository Structure

```text
c:\BLOCKTRACE AI\
├── apps/
│   ├── web/                       # Next.js App Router frontend (@blocktrace/web)
│   └── api/                       # Single deployable FastAPI modular monolith
│       ├── alembic/               # Database migration environment
│       ├── alembic.ini
│       ├── app/
│       │   ├── api/routes/        # HTTP route handlers (thin layer)
│       │   ├── core/              # Settings, redacting logging, provenance enums
│       │   ├── db/                # SQLAlchemy declarative base
│       │   └── main.py            # FastAPI factory & middleware
│       └── tests/                 # API foundation tests
├── packages/
│   ├── configuration/             # Shared strict tsconfig presets
│   ├── shared-types/              # Shared TS enums & API DTO contracts
│   └── ui/                        # Shared UI metadata/tokens foundation
├── services/                      # Python domain boundary packages (NOT microservices)
│   ├── blockchain/                # Provider adapter protocols (EVM & BTC UTXO)
│   ├── tracing/                   # Fund-flow tracing & graph analytics boundary
│   ├── attribution/               # Exchange attribution & label confidence boundary
│   ├── intelligence/              # Wallet/tx/risk & cross-case intelligence boundary
│   ├── ai_orchestration/          # LLM adapters, structured outputs, tool loop boundary
│   ├── evidence/                  # SHA-256 vault, object storage, custody boundary
│   └── reporting/                 # Forensic report & replay boundary
├── infrastructure/
│   ├── docker/docker-compose.yml  # Local Postgres, Redis, MinIO template
│   └── deployment/                # Future deployment manifests
├── tests/
│   ├── integration/               # Future DB/provider integration tests
│   └── e2e/                       # Future Playwright end-to-end tests
├── scripts/                       # Future maintenance/dev scripts
├── docs/                          # Audit, architecture, standards, phase reports
├── .env.example
├── .editorconfig
├── .gitignore
├── package.json
├── pnpm-workspace.yaml
├── turbo.json
├── pyproject.toml
├── uv.lock
└── README.md
```

*Note:* `services/ai_orchestration` uses an underscore so it is directly importable as a standard Python package without import hooks.

---

## 4. Architectural Principles

1. **Modular monolith first:** One backend deployment, clear package boundaries, zero premature distributed-system overhead.
2. **Evidence before inference:** Every data record and output carries explicit provenance: `LIVE`, `VERIFIED`, `INFERRED`, `DEMONSTRATION`, or `UNAVAILABLE`.
3. **No silent fallbacks:** Unavailable external providers or databases report `UNAVAILABLE` / `unconfigured` honestly — never fabricated data.
4. **Backend owns business logic:** The frontend (`apps/web`) handles presentation and typed API calls only.
5. **Database-backed persistence:** Never substitute in-memory dicts/lists for real PostgreSQL persistence.
6. **Acyclic domain dependencies:** Lower-level domain primitives must never import route handlers or higher-level orchestration.

---

## 5. Domain Boundaries (17 Target Domains)

| # | Domain | Module Location | Primary Responsibility | Data Ownership |
| --- | --- | --- | --- | --- |
| 1 | Identity & Access Management | `apps/api/app/core` + future `auth` module | Users, sessions/JWT, RBAC, per-case access checks | `users`, `roles`, `sessions` |
| 2 | Investigation Management | future `apps/api` module | Case lifecycle, assignments, collaboration notes | `cases`, `case_members` |
| 3 | Victim Intelligence Intake | future `apps/api` module | Validated intake of victim complaints & suspect wallets (no private keys) | `complaints`, `intake_wallets` |
| 4 | Blockchain Data Acquisition | `services/blockchain` | Provider adapters (EVM & BTC UTXO), normalization, caching | `raw_provider_snapshots`, `chain_sync_state` |
| 5 | Wallet Intelligence | `services/intelligence` | Aggregated wallet summaries, first/last seen, interaction stats | `wallets` |
| 6 | Transaction Intelligence | `services/intelligence` | Normalized EVM transfers & BTC UTXO input/output records | `transactions`, `transfers`, `utxo_inputs/outputs` |
| 7 | Fund Tracing | `services/tracing` | Bounded multi-hop forward/backward tracing & peel-chain rules | `trace_jobs`, `trace_paths` |
| 8 | Graph Intelligence | `services/tracing` | NetworkX subgraph analysis, centrality, shortest paths | Derived from canonical DB edges |
| 9 | Exchange Attribution | `services/attribution` | Evidence-backed exchange deposit/hot-wallet labels & confidence | `attribution_labels`, `label_sources` |
| 10 | AI Investigation Orchestration | `services/ai_orchestration` | LLM client abstraction, scoped read-only tools, execution logs | `ai_runs`, `ai_tool_calls` |
| 11 | Risk Intelligence | `services/intelligence` | Explainable rule-based risk indicators & anomaly signals | `risk_assessments`, `risk_signals` |
| 12 | Cross-Case Intelligence | `services/intelligence` | Shared wallet/entity overlap across separate investigations | `case_entities`, `entity_links` |
| 13 | Evidence Management | `services/evidence` | SHA-256 hashing, S3 object storage, integrity verification | `evidence_items`, `custody_events` |
| 14 | Investigation Replay | `services/reporting` | Deterministic replay of past trace/AI steps and evidence state | Reads immutable snapshots & logs |
| 15 | Reporting | `services/reporting` | Structured forensic report generation with cited evidence IDs | `reports` |
| 16 | Monitoring & Alerts | future worker + `apps/api` module | Watchlists, webhook/alert rules, background polling | `watchlists`, `alerts` |
| 17 | Audit & Governance | `apps/api/app/core` + `services/evidence` | Append-only audit events, actor/action/timestamp history | `audit_events` |

### Allowed Dependency Direction

```text
apps/web  ──HTTP/JSON──▶  apps/api (routes)
                              │
                              ├──▶ services/reporting ──▶ services/evidence
                              ├──▶ services/ai_orchestration ──▶ services/{tracing,attribution,intelligence} (read-only tools)
                              ├──▶ services/tracing ──▶ services/blockchain (via normalized contracts)
                              ├──▶ services/attribution
                              └──▶ services/intelligence
```

No `services/*` package may import `apps/api/app/api/routes/*`. Shared enums live in `apps/api/app/core/provenance.py` (mirrored in `packages/shared-types`).

---

## 6. Frontend Architecture

- **Framework:** Next.js App Router (`apps/web`), React 19, TypeScript strict mode, Tailwind CSS.
- **Shared Packages:** `@blocktrace/shared-types` for canonical enums/DTOs, `@blocktrace/ui` for provenance display metadata and future shared components, `@blocktrace/configuration` for strict `tsconfig` presets.
- **API Client:** Typed fetch helpers in `apps/web/src/lib/api-client.ts` reading `NEXT_PUBLIC_API_BASE_URL` (non-secret).

---

## 7. Backend Architecture

- **Entrypoint:** `apps/api/app/main.py` via `create_app()` factory.
- **Configuration:** `apps/api/app/core/config.py` (Pydantic v2 `BaseSettings`) with production fail-fast validation for `SECRET_KEY`, `APP_DEBUG`, and `DATABASE_URL`.
- **Logging:** `apps/api/app/core/logging.py` with sensitive-pattern suppression filter.
- **System Endpoints:** `/health` (process liveness) and `/ready` (honest dependency status).

---

## 8. Database Strategy

- **Primary Store:** PostgreSQL via SQLAlchemy 2.x and Alembic migrations (`apps/api/alembic`).
- **Idempotency:** Unique constraints on `(chain, tx_hash)` and `(chain, address)`.
- **Separation of Concerns:** Immutable raw provider snapshots and append-only audit/custody tables are kept distinct from mutable analytical hypotheses.
- **Local Status:** No database instance is running yet; Docker Compose (`infrastructure/docker/docker-compose.yml`) is prepared for local provisioning.

---

## 9. Blockchain Adapter Strategy

Two distinct transaction models are enforced from the start:

1. **`EVM_ACCOUNT`** (`ethereum`, `polygon`, `bsc`, `arbitrum`): account balances, native/ERC-20 transfers, internal transactions, bridge events.
2. **`BITCOIN_UTXO`** (`bitcoin`): transaction inputs, outputs, change/co-spend heuristics.

`services/blockchain/contracts.py` defines the `ChainProviderAdapter` protocol. Concrete vendor adapters (Alchemy, Etherscan v2, Blockstream, Blockchair) must declare per-network support explicitly and never leak vendor-specific payloads into tracing logic. **No blockchain network is integrated yet.**

---

## 10. AI Orchestration Strategy

- **Authority rule:** AI is never the authoritative source of blockchain facts.
- **Tool calling:** Agents invoke strictly scoped, read-only forensic tools backed by PostgreSQL and normalized blockchain adapters.
- **Structured outputs:** Every LLM response must validate against strict Pydantic v2 schemas containing cited evidence IDs, confidence level, and uncertainty notes.
- **Traceability:** All prompts, model identifiers, tool calls, inputs, outputs, and latencies will be persisted for investigator audit and replay.
- **Status:** No LLM provider or agent is implemented yet.

---

## 11. Evidence Architecture

- Compute **SHA-256** digests on ingestion for every uploaded file, provider snapshot, and exported report.
- Store binary artifacts in **S3-compatible object storage** (MinIO locally, S3/GCS/R2 in production) using UUID/hash-addressed keys outside the web root.
- Record every read/write/verify/export in an **append-only chain-of-custody log**.

---

## 12. Security Boundaries

- **Secrets:** Managed exclusively through environment variables / secret managers. `.gitignore` blocks `.env*` (except `.env.example`), keys, DB dumps, and evidence blobs.
- **Zero private-key storage:** Victim complaints and configuration must never request or persist cryptocurrency private keys or seed phrases.
- **HTTP Hardening:** Explicit CORS allowlist, `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and docs disabled in production.
- **Future Controls:** Auth/RBAC, strict address/input validation, upload sandboxing, rate limiting, and CI security scanning (`ruff S`, `pip-audit`, `pnpm audit`).

---

## 13. Scalability Strategy

- Start with **one FastAPI deployment + PostgreSQL + Redis + MinIO**.
- Cache immutable confirmed blockchain data in PostgreSQL/Redis to protect provider quotas.
- Bound multi-hop traces (`max_hops`, `max_nodes`, value thresholds) to prevent super-node explosions.
- Extract heavy background workers (tracing, alert polling, ML scoring) into separate worker processes running from the same codebase before ever considering full microservices.
