# BLOCKTRACE AI — Repository Inspection & Technical Audit

**Audit Date:** 2026-12-29
**Target Repository:** `c:\BLOCKTRACE AI`
**Problem Statement:** SIH26183 — *Real-Time Identification of Fraud-Linked Cryptocurrency Exchanges from Victim-Reported Suspect Wallet Addresses through Automated Blockchain Analytics*
**Phase / Step:** Phase 01 — Prompt 01 (Read-Only Inspection & Baseline Audit)

---

## 1. Executive Summary

`c:\BLOCKTRACE AI` is currently a **completely empty greenfield directory**. Direct inspection confirmed:

- **0 files and 0 subdirectories** (including hidden files).
- **No Git repository initialized** (`git status` returned `fatal: not a git repository`).
- **No existing frontend, backend, database schema, Docker setup, documentation, dependencies, or tests.**

Because there is no existing codebase to preserve or migrate, BLOCKTRACE AI has a clean architectural slate. This eliminates legacy migration risk and allows the platform to be structured cleanly from day one as a **modular monolith** aligned with SIH26183 and the Real-Product Engineering Rules (strict provenance labeling, no fabricated data, no frontend-only business logic, database-backed persistence, and evidence-first forensics).

However, **local infrastructure prerequisites are incomplete**: while Python 3.12, `uv`, Node.js 24, `npm`, `pnpm`, and Git are installed on this Windows host, **Docker, Docker Compose, WSL, PostgreSQL (`psql`), and Redis (`redis-server`) are not installed**. Resolving local runtime/database provisioning before implementing persistence and background workers is the highest-priority operational prerequisite.

---

## 2. Existing Technology Stack

### 2.1 Repository Stack

| Layer | Current State |
| --- | --- |
| Frontend | None present |
| Backend | None present |
| Database / Migrations | None present |
| Cache / Queue | None present |
| Containerization / CI/CD | None present |
| Documentation | None present (until this audit file) |
| Version Control | Not initialized |

### 2.2 Inspected Local Workstation Toolchain

Verified directly via PowerShell on Windows (PowerShell 5.1):

| Tool | Status | Version / Details |
| --- | --- | --- |
| Python (`python` / `py`) | Installed | `Python 3.12.10` |
| `pip` | Installed | `26.3.1` |
| `uv` | Installed | `0.13.12` |
| `poetry` | Missing | Not found on `PATH` |
| Node.js (`node`) | Installed | `v24.21.0` |
| `npm` | Installed | `11.19.0` |
| `pnpm` | Installed | `12.31.0` |
| `yarn` | Missing | Not found on `PATH` |
| `git` | Installed | `2.55.0.windows.5` |
| `docker` / `docker compose` | Missing | Not found on `PATH` |
| `wsl` | Missing | Not installed |
| `psql` (PostgreSQL CLI) | Missing | Not found on `PATH` |
| `redis-server` | Missing | Not found on `PATH` |

---

## 3. Frontend Architecture Assessment

**Status:** Not initialized. No framework, router, component library, design system, state management, API client, authentication UI, responsive layout, or build configuration exists.

**Readiness Assessment:**
- The installed **Node.js `v24.21.0`** with **`pnpm 12.31.0`** / **`npm 11.19.0`** is ready to scaffold a Next.js + React + TypeScript + Tailwind CSS frontend.
- Because no legacy UI exists, there are no conflicting CSS systems or broken client builds to untangle.
- Architectural note: verify compatibility of all chosen frontend packages (especially graph visualization libraries such as Cytoscape.js, React Flow, or Sigma.js) with Node 24 and React 19 / Next.js App Router before locking dependencies.

---

## 4. Backend Architecture Assessment

**Status:** Not initialized. No web framework, API endpoints, domain services, validation schemas, auth/authz layer, ORM, migrations, error handlers, background task runners, or external API clients exist.

**Readiness Assessment:**
- **Python `3.12.10`** with **`uv 0.13.12`** is well-suited for a FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic modular monolith.
- Python 3.12 also has strong compatibility with scientific/graph/ML ecosystems (`httpx`, `networkx`, `scikit-learn`, `numpy`, `pandas`, LLM SDKs).
- Enforce a strict layering rule from day one: `API routers → domain services → provider adapters / repositories`, with zero blockchain/risk/forensic business logic living in the frontend.

---

## 5. Infrastructure Assessment

**Status:** Not initialized. No `Dockerfile`, `docker-compose.yml`, `.env.example`, CI/CD workflows (`.github/workflows/`), logging configuration, metrics, or dev scripts exist.

**Local Host Gaps:**
- **Docker / Docker Compose unavailable** and **WSL is not installed**, meaning containerized local PostgreSQL/Redis/MinIO cannot currently be started on this machine without installing Docker Desktop (with WSL2) or using native/managed services.
- **Native `psql` and `redis-server` unavailable** on `PATH`.
- **Recommendation:** Before Phase 02 database integration, decide whether local development will run via (a) Docker Desktop + WSL2 (preferred for parity with production and easy PostgreSQL + Redis + MinIO/S3-compatible object storage), (b) managed cloud dev instances (e.g., Supabase/Neon PostgreSQL + Upstash Redis), or (c) native Windows PostgreSQL installation + SQLite only for fast unit tests (never as a silent production/runtime replacement).

---

## 6. Dependency Assessment

**Status:** No dependency manifests exist (`package.json`, `pnpm-lock.yaml`, `pyproject.toml`, `requirements.txt`, `uv.lock` are all absent).

| Check | Result |
| --- | --- |
| Installed project packages | None |
| Version conflicts | None |
| Duplicate or unnecessary libraries | None |
| Known vulnerable dependencies | Not applicable (no manifests to scan; no vulnerability scan executed) |
| Missing essential dependencies | All core frontend, backend, DB, blockchain HTTP, testing, and AI SDK dependencies are yet to be selected and installed |

**Recommended dependency hygiene:**
- Use **`uv`** with `pyproject.toml` + `uv.lock` for backend Python dependency locking (single source of truth; avoid mixing `pip freeze` and `requirements.txt` manually).
- Use **`pnpm`** (or `npm`) with a single committed lockfile for the frontend.
- Audit dependencies in CI (`pip-audit` / `uv`, `pnpm audit` / `npm audit`) once packages are added.

---

## 7. Existing Implementation Inventory

| Area | Files Found | Status |
| --- | --- | --- |
| Root | *(none)* | Empty |
| Frontend | *(none)* | Not created |
| Backend | *(none)* | Not created |
| Database / Migrations | *(none)* | Not created |
| Infrastructure / DevOps | *(none)* | Not created |
| Docs | *(none prior to this audit)* | Created `docs/REPOSITORY_AUDIT.md` |
| Tests | *(none)* | Not created |

---

## 8. Working Functionality

**None.** There is currently no runnable application, server, UI, API, script, or database in the repository.

---

## 9. Incomplete Functionality

Everything required for BLOCKTRACE AI (SIH26183) is unimplemented:

- Victim complaint & suspect wallet intake.
- Multi-chain blockchain data ingestion and normalization.
- Transaction and wallet intelligence.
- Automated multi-hop fund-flow tracing.
- Interactive blockchain investigation graph.
- Evidence-backed cryptocurrency exchange attribution.
- Autonomous AI investigation agent workflows & execution logs.
- Explainable risk scoring and anomaly detection.
- Cross-investigation relationship discovery.
- Digital evidence vault (SHA-256 hashing, chain of custody, verification).
- Investigation replay and forensic report generation.
- Authentication, RBAC, investigator collaboration, real-time monitoring, and alerts.

---

## 10. Broken or Duplicated Implementations

**None found** (because the directory is empty). There are no broken imports, dead code, duplicate files, naming inconsistencies, or configuration conflicts yet.

---

## 11. Security Findings

No source code, config files, `.env` files, or secrets exist to leak, so **no static code vulnerabilities or exposed credentials were found** in the repository. However, the absence of foundational security controls creates immediate **design-time risks** that must be addressed as implementation begins:

| ID | Finding | Severity | Description | Remediation Recommendation |
| --- | --- | --- | --- | --- |
| SEC-01 | No secret management or `.gitignore` baseline | **High** | Without `.gitignore` and `.env.example`, future API keys (Alchemy, Etherscan, LLM APIs, DB credentials) risk accidental Git commits. | Initialize Git with a strict `.gitignore` (`.env*`, keys, DB dumps, evidence artifacts, `.venv`, `node_modules`) and provide `.env.example` with placeholder names only before writing any integration code. |
| SEC-02 | No authentication or authorization layer | **High** | Forensic case data and victim complaints are sensitive; unauthenticated endpoints would expose personally identifiable and investigative data. | Design JWT/session-based auth with server-side RBAC (`admin`, `lead_investigator`, `analyst`, `viewer`) and per-case access checks on every protected API route. |
| SEC-03 | Unvalidated blockchain addresses & SSRF/injection risks | **High** | User-supplied wallet addresses, tx hashes, case attachments, and free-text complaint fields can trigger injection, malformed RPC calls, or malicious uploads. | Use strict Pydantic v2 validation (EVM checksum/hex regex, BTC Base58/Bech32 validation, chain allowlists), parameterized SQLAlchemy queries only, and allowlisted/sandboxed file uploads (size limit, MIME check, hash-addressed storage outside web root). |
| SEC-04 | Missing rate limiting & provider quota protection | **Medium** | Automated tracing can exhaust paid/free blockchain and LLM API quotas or enable denial-of-service. | Add Redis-backed (or middleware) rate limiting on public/intake endpoints, bounded trace depth/node caps, caching of immutable confirmed tx data, and exponential backoff with circuit breakers. |
| SEC-05 | Missing audit logging & chain-of-custody controls | **Medium** | Forensic findings require tamper-evident provenance of who viewed, edited, exported, or verified evidence. | Implement append-only audit log tables recording actor, action, target entity, timestamp (UTC), IP/user-agent, and SHA-256 digests for evidence artifacts. |
| SEC-06 | Private key / seed phrase handling risk | **Critical (Policy)** | Victim complaints may inadvertently include sensitive credentials, private keys, or seed phrases. | Never request, store, or process private keys or seed phrases. Add explicit UI warnings and optional intake sanitization/redaction checks to prevent persisting sensitive secrets. |
| SEC-07 | Security & dependency scanning not yet run | **Informational** | No manifests or code exist to run SAST or dependency CVE scans. | Add automated `ruff`, `bandit`, `pip-audit`, and `pnpm audit` / ESLint security checks in CI once code is scaffolded. |

*Note: No secret values were discovered or reproduced. No automated security scanner was executed because the repository is empty.*

---

## 12. Blockchain Integration Readiness

**Repository Readiness:** **0% implemented.** Zero SDKs, adapters, chain configs, or provider credentials exist.

### 12.1 Target Network & Provider Feasibility Matrix

Provider support must not be assumed uniform across all five networks. Based on documented provider capabilities (to be verified live against current API plans and rate limits before integration):

| Network | Architecture | Alchemy | Etherscan Family (v2 Unified API) | Blockchair | Blockstream | Integration Notes |
| --- | --- | --- | --- | --- | --- | --- |
| **Ethereum** | EVM (account-based) | Strong (RPC, Asset Transfers, Trace/Debug APIs on higher tiers) | Strong (tx list, ERC-20/internal txs, labels/contract ABI) | Supported (REST explorer API) | Not supported | Primary SIH demo target; rich token & bridge activity. |
| **Bitcoin** | UTXO-based | Not a general BTC indexing replacement (primarily EVM/Solana ecosystem) | Not supported | Supported (UTXO, tx history, multi-input/output) | Strong (`esplora` REST API for BTC mainnet/testnet; self-hostable) | Requires a **separate UTXO data model** (inputs/outputs, change heuristics, co-spending) distinct from EVM transfers. |
| **Polygon** | EVM (PoS) | Strong (RPC, Asset Transfers) | Supported via Etherscan v2 / Polygonscan | Supported (check tier/rate limits) | Not supported | Check bridged stablecoin flows (USDC/USDT). |
| **BNB Smart Chain** | EVM | Supported on newer plans (verify plan availability) | Supported via Etherscan v2 / BscScan | Supported | Not supported | Common scam/fraud cash-out rail; high tx throughput requires pagination caps. |
| **Arbitrum** | EVM L2 (Rollup) | Strong (RPC, Asset Transfers) | Supported via Etherscan v2 / Arbiscan | Limited/verify current support | Not supported | Fast block times; account for L1↔L2 bridge transactions during tracing. |

### 12.2 Architectural Implications & Limitations

1. **Provider Abstraction Layer (Adapter Pattern):** Define unified internal interfaces (e.g., `ChainDataProvider` with separate `EVMAdapter` and `BitcoinUTXOAdapter`) returning normalized internal models tagged with `data_source` (`alchemy`, `etherscan_v2`, `blockstream`, `blockchair`), `verification_status` (`LIVE`, `VERIFIED`, `INFERRED`, `DEMONSTRATION`), and `fetched_at` timestamps.
2. **No Silent Fallbacks to Fake Data:** If a live provider returns HTTP 429, 5xx, or lacks an API key, explicitly surface `UNAVAILABLE` / `DEGRADED` status in API responses and UI. Never fall back to fabricated transactions.
3. **API Rate Limits & Subscription Tiers:** Free tiers impose strict RPS/daily quotas and often restrict internal traces, historical archive queries, or multi-chain coverage. Implement response caching in PostgreSQL/Redis for immutable confirmed blocks/transactions, bounded hop/fan-out tracing limits, and async background jobs for deep traces.
4. **Exchange Attribution Realism:** Public explorer APIs rarely provide exhaustive, legally verified exchange deposit-address attribution. Store attribution labels as structured records with `source`, `confidence_level`, `evidence_ref`, and `attribution_type` (`VERIFIED` documented public tag vs. `INFERRED` heuristic clustering), and **never** assert common ownership or criminal guilt solely from an address hop or label.
5. **Recommended Python Dependencies (when implementing):** `httpx` (async REST calls with timeouts/retries), `web3` or lightweight JSON-RPC client where needed, `pydantic` v2 for strict normalization schemas. Avoid heavy blockchain SDK bloat until a specific provider requires it.

---

## 13. AI Integration Readiness

**Repository Readiness:** **0% implemented.**

To support reliable, evidence-grounded autonomous investigations without hallucinated findings:

- **LLM API Integration:** Use a provider-agnostic client interface (supporting OpenAI/Anthropic/Gemini via environment-configured API keys, zero hardcoded keys).
- **Structured Outputs:** Enforce JSON Schema / Pydantic v2 output validation for every LLM call (hypothesis, supporting `tx_hash` references, confidence level, uncertainty notes, recommended next tool call).
- **Tool Calling:** Expose strictly scoped, read-only forensic tools to investigation agents (e.g., `get_wallet_summary`, `get_normalized_transfers`, `trace_fund_flow_hop`, `lookup_exchange_labels`, `check_cross_case_links`). Agents must never fabricate tool results or mutate evidence records directly.
- **Agent Orchestration & Execution Logs:** Persist every agent run, step, tool invocation, input parameters, raw tool output reference, LLM prompt/model version, latency, and token usage in PostgreSQL so investigators can audit and replay reasoning.
- **Evidence-Grounded Reasoning:** Every claim in an AI summary must link to verifiable evidence IDs (`tx_hash`, block number, address, or database record ID). Unverified inferences must be labeled **`INFERRED`**.

---

## 14. Graph Intelligence Readiness

**Repository Readiness:** **0% implemented.**

- **Data Modeling:** Store canonical normalized graph nodes (`wallets`, `contracts`, `exchange_clusters`, `cases`) and directed edges (`transactions`, `token_transfers`, `bridge_links`, `co_spend_links`) in PostgreSQL first. This handles modular-monolith queries cleanly without adding a separate graph database (e.g., Neo4j) prematurely.
- **Processing Engine:** Use Python `networkx` for in-memory subgraph analysis on bounded multi-hop traces (shortest path to known exchange clusters, peel-chain/fan-out detection, taint/flow scoring, centrality). Add a dedicated graph DB only if cross-case graph scale demonstrably exceeds PostgreSQL + recursive CTEs / `networkx`.
- **Multi-Hop & Cross-Case Analysis:** Enforce strict configurable limits (`max_hops`, `max_nodes`, `min_value_usd_or_native`, time window) to prevent super-node explosions (e.g., hot wallets with millions of transactions). Cross-case wallet overlap queries should run via indexed PostgreSQL junction tables (`case_entities`).
- **Visualization (Frontend):** Interactive graph canvas in Next.js using a proven library (e.g., **Cytoscape.js** or **React Flow**), supporting node expansion, filtering by chain/token/date/confidence, provenance badges (`LIVE`/`VERIFIED`/`INFERRED`/`DEMONSTRATION`), and click-to-inspect evidence sidebars.

---

## 15. Evidence Management Readiness

**Repository Readiness:** **0% implemented.**

For court/law-enforcement-oriented digital forensics:

- **SHA-256 Hashing:** Compute SHA-256 digests on every uploaded complaint attachment, raw API evidence snapshot, and generated forensic report at ingestion time.
- **Integrity Verification:** Provide a deterministic verification routine comparing stored object bytes against the database-recorded SHA-256 digest and timestamp.
- **Immutable-Style Audit History:** Use append-only `audit_events` / `chain_of_custody` tables (no `UPDATE`/`DELETE` paths in the application layer; consider DB-level triggers or permissions to enforce immutability).
- **Secure Storage:** Use an S3-compatible object store abstraction (e.g., MinIO locally via Docker, AWS S3 / GCS / Cloudflare R2 in production) rather than storing raw blobs in PostgreSQL or ephemeral local folders. Store object keys as UUID/hash-addressed paths outside the web root.
- **Provenance Separation:** Clearly separate raw immutable provider snapshots (evidence) from derived analytical interpretations (hypotheses/risk scores).

---

## 16. Database Readiness

**Repository Readiness:** **0% implemented.** No database engine, connection config, SQLAlchemy models, or Alembic migrations exist.

- **Local Tooling Gap:** Neither `psql` nor Docker is installed locally yet.
- **Target Database:** **PostgreSQL** (with SQLAlchemy 2.x + Alembic) is the recommended primary store for relational case data, normalized blockchain transactions, attribution labels with provenance, AI execution logs, and append-only audit trails.
- **Schema Design Principle:** Partition/index by `(chain, tx_hash)`, `(chain, address)`, and `block_timestamp`; enforce uniqueness constraints to keep ingestion idempotent; never replace database persistence with in-memory lists/dicts.

---

## 17. Testing Readiness

**Repository Readiness:** **0% implemented.** No unit, integration, contract, E2E, or security tests exist. No tests were executed during this audit.

**Recommended Baseline (to establish in Phase 02+):**
- **Backend:** `pytest`, `pytest-asyncio`, `httpx.AsyncClient`, mocked provider fixture tests (explicitly marked as synthetic test fixtures, never exposed as live data), and Alembic migration up/down smoke tests.
- **Frontend:** TypeScript strict checking (`tsc --noEmit`), ESLint, Vitest + React Testing Library for critical UI components, and Playwright for end-to-end investigation workflows once UI flows exist.
- **CI Gates:** Lint, type-check, unit tests, and dependency audit on every push/PR.

---

## 18. Recommended Final Architecture

Because the repository is empty, we should adopt the proposed **modular monolith** architecture directly, with zero unnecessary microservices:

```text
c:\BLOCKTRACE AI\
├── frontend/                     # Next.js (App Router) + React + TypeScript + Tailwind CSS
│   └── src/
│       ├── app/                  # Routes & layouts
│       ├── components/           # UI, provenance badges, investigation graph
│       ├── lib/                  # Typed API client, auth helpers, validation
│       └── types/                # Shared DTO types
├── backend/                      # Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic
│   └── app/
│       ├── core/                 # Config, security/auth, logging, rate limiting, errors
│       ├── db/                   # Engine, session, base models, migrations/
│       ├── modules/
│       │   ├── auth/             # Users, sessions/JWT, RBAC
│       │   ├── cases/            # Victim complaints, case lifecycle, collaboration
│       │   ├── blockchain/       # Chain adapters (EVM, BTC UTXO), normalization, caching
│       │   ├── tracing/          # Multi-hop fund-flow engine, graph construction (NetworkX)
│       │   ├── attribution/      # Exchange labels, sources, confidence, clustering rules
│       │   ├── risk/             # Explainable heuristics & anomaly indicators
│       │   ├── ai_agents/        # LLM client, tool-calling loop, execution logs
│       │   ├── evidence/         # SHA-256 vault, object storage, chain of custody, reports
│       │   └── monitoring/       # Watchlists, alerts, background job triggers
│       ├── workers/              # Async/background job runner (Redis-backed when ready)
│       └── main.py               # FastAPI entrypoint
├── infra/                        # Dockerfiles, docker-compose.yml (Postgres, Redis, MinIO)
├── docs/                         # Architecture, ADRs, API docs, audit
│   └── REPOSITORY_AUDIT.md       # This document
├── .env.example                  # Documented variable names (no secrets)
├── .gitignore
└── README.md
```

**Why this fits SIH26183:**
- Keeps development velocity high (single backend deployable, clear domain boundaries).
- Allows independent extraction of heavy tracing/worker/ML workloads later only if profiling demonstrates a real bottleneck.
- Enforces the Real-Product Engineering Rules structurally: provenance enums, provider adapters, database-first persistence, append-only evidence history, and zero frontend business logic.

---

## 19. Required Architectural Changes

Since no existing architecture exists, the required changes are **foundational bootstrapping decisions** (for Phase 02, not executed in this prompt):

1. Initialize Git repository with strict `.gitignore` and `.env.example`.
2. Provision local database/cache/storage runtime (recommended: install Docker Desktop + WSL2 so PostgreSQL, Redis, and MinIO run reproducibly via `docker-compose.yml`).
3. Scaffold the `backend/` FastAPI modular monolith using `uv` + Python 3.12 + SQLAlchemy 2.x + Alembic.
4. Scaffold the `frontend/` Next.js + TypeScript + Tailwind CSS app using `pnpm`.
5. Establish shared provenance types (`LIVE`, `VERIFIED`, `INFERRED`, `DEMONSTRATION`, `UNAVAILABLE`) across database enums, API schemas, and UI badges.

---

## 20. Existing Files and Functionality That Must Be Preserved

No pre-existing source files, configs, assets, or working functionality were present in `c:\BLOCKTRACE AI` prior to this audit. The only file created in this step is:

- `docs/REPOSITORY_AUDIT.md` (must be preserved as the Phase 01 baseline record).

---

## 21. Prioritized Technical Risks

| Priority | Risk | Impact | Mitigation |
| --- | --- | --- | --- |
| **P0** | Missing local Docker / WSL / PostgreSQL / Redis | Blocks real DB persistence, migrations, caching, and background tracing tests | Provision Docker Desktop + WSL2 (or agree on managed dev PostgreSQL/Redis) before Phase 02 DB work. |
| **P0** | Uninitialized Git & missing `.gitignore` | No history, rollback safety, or secret-commit protection | Run `git init` and add `.gitignore` + `.env.example` as the very first setup step. |
| **P1** | Blockchain API rate limits & uneven chain support | Multi-hop traces fail or stall across ETH/BTC/Polygon/BSC/Arbitrum | Build adapter interface with per-chain capability flags, caching, pagination caps, and explicit `UNAVAILABLE` error states. |
| **P1** | False-positive exchange attribution / legal risk | Misidentifying innocent wallets as fraud-linked or criminal | Enforce provenance metadata, source citations, confidence bands, and human-in-the-loop language (`INFERRED` vs `VERIFIED`). |
| **P1** | EVM vs. Bitcoin UTXO data model mismatch | Forced single-schema design breaks BTC input/output tracing | Model normalized transfers alongside chain-specific raw payloads and separate UTXO vs. EVM trace adapters. |
| **P2** | Super-node graph explosion during multi-hop tracing | Memory spikes, API quota burn, unusable graph UI | Enforce `max_hops`, `max_nodes`, value thresholds, and async job execution with progress status. |
| **P2** | LLM hallucination of tx hashes or findings | Destroys forensic credibility | Strict Pydantic tool-calling schemas, mandatory evidence ID citations, persisted execution logs, and `INFERRED` labeling. |
| **P2** | Node 24 ecosystem edge cases | Minor compatibility issues with older JS tooling | Test Next.js/graph-library installation cleanly and pin exact versions via lockfile. |

---

## 22. Recommended Implementation Sequence for the Next Development Step

Recommended scope for **Phase 01 — Prompt 02 (Foundation & Skeleton Setup)**:

1. **Repository hygiene:** Initialize Git, create `.gitignore`, `.env.example`, and top-level `README.md`.
2. **Infrastructure baseline:** Create `infra/docker-compose.yml` (PostgreSQL, Redis, MinIO) and document native/cloud fallback setup instructions for Windows hosts without Docker.
3. **Backend foundation:** Scaffold `backend/` with `uv`, FastAPI, Pydantic Settings, SQLAlchemy 2.x, Alembic, structured logging, health/readiness endpoints (`/health`, `/ready`), and core provenance enums.
4. **Core database schema (migration 001):** Users/RBAC, cases/complaints, watchlisted/suspect wallets, normalized blockchain transactions/transfers, exchange attribution labels, evidence items (SHA-256 + object key), and append-only audit events.
5. **Frontend foundation:** Scaffold `frontend/` with Next.js + TypeScript + Tailwind CSS, typed API client, basic authenticated shell, and provenance badge components (explicitly showing real backend status — no fake dashboards).
6. **Baseline verification:** Verify backend tests (`pytest`), migration application, frontend type-check/build, and `/health` + `/ready` connectivity end-to-end.

---

*Audit completed strictly within read-only inspection boundaries. No application code, dependencies, or infrastructure files were generated, and no tests or security scans were executed against non-existent code. Stopping for review before Phase 02.*
