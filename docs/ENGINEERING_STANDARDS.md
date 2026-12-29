# BLOCKTRACE AI — Engineering Standards

These standards apply to every commit, module, and phase of BLOCKTRACE AI.

---

## 1. Naming Conventions

- **Python packages / modules / functions:** `snake_case` (e.g., `services/ai_orchestration`, `fetch_wallet_summary`).
- **Python classes / Protocols / Pydantic models:** `PascalCase` (e.g., `ChainProviderAdapter`, `ReadinessResponse`).
- **TypeScript / React files:** `kebab-case.ts` for utilities, `PascalCase.tsx` for React components.
- **Workspace packages:** `@blocktrace/<name>` (e.g., `@blocktrace/shared-types`).
- **Database tables / columns:** `snake_case`, plural table names (`cases`, `evidence_items`, `audit_events`).
- **Environment variables:** `UPPER_SNAKE_CASE` (public frontend vars prefixed with `NEXT_PUBLIC_`).

---

## 2. Coding Standards

- Follow `.editorconfig` (UTF-8, LF line endings, final newline; 4 spaces for Python, 2 spaces for TS/JS/JSON/YAML).
- Keep functions small, cohesive, and free of side effects inside pure analytics logic.
- Python linting and formatting: **Ruff** (`ruff check .`, `ruff format --check .`), line length `100`.
- Frontend linting: **ESLint** (`eslint src --max-warnings 0`).

---

## 3. Type Safety

- **TypeScript:** `strict: true`, `noUncheckedIndexedAccess: true`, `noImplicitOverride: true`. Avoid `any`; use `unknown` + narrowing or shared DTOs from `@blocktrace/shared-types`.
- **Python:** **mypy strict mode** (`disallow_untyped_defs`, `strict = true`). Every public function, route handler, and domain contract requires explicit type annotations.
- **Runtime validation:** Validate all external inputs and provider responses with **Pydantic v2** schemas.

---

## 4. Error Handling

- Never swallow exceptions silently.
- Never fall back from a failed live provider to fabricated or cached-as-live data.
- Return structured HTTP errors with clear status codes and non-sensitive messages (never leak stack traces, SQL, or tokens in production responses).
- Use explicit provenance status (`UNAVAILABLE`) when an external dependency cannot be reached.

---

## 5. API Design

- RESTful JSON APIs under FastAPI with Pydantic request/response schemas.
- Version domain endpoints under `/api/v1/...` as modules are introduced (system probes stay at `/health` and `/ready`).
- Include request IDs (`X-Request-ID`) for traceability.
- Paginate all list/history endpoints with explicit bounds.

---

## 6. Logging Standards

- Use structured key=value or JSON logs with UTC timestamps and `X-Request-ID` correlation.
- **Never log:** API keys, passwords, JWTs, bearer tokens, private keys, seed phrases, raw victim PII, or full sensitive complaint payloads.
- Apply the redacting filter in `apps/api/app/core/logging.py`.

---

## 7. Security Standards

- Zero hardcoded secrets or credentials.
- Never request, accept, log, or store cryptocurrency private keys or seed phrases.
- Use parameterized SQLAlchemy queries exclusively.
- Validate blockchain addresses strictly per chain model (EVM vs. Bitcoin).
- Store uploaded evidence outside the web root with SHA-256 verification and size/MIME limits.
- Enforce server-side authentication and RBAC on all sensitive endpoints.

---

## 8. Testing Standards

- **Backend:** `pytest` + `pytest-asyncio` under `apps/api/tests/` and `tests/integration/`.
- **Frontend:** Type checking (`tsc --noEmit`), ESLint, and future Vitest/Playwright suites under `tests/e2e/`.
- Synthetic fixtures are permitted **only** inside automated tests or explicitly labeled `DEMONSTRATION` modes.
- Never claim a test passed without actually running it.

---

## 9. Documentation Standards

- Keep `docs/ARCHITECTURE.md` updated whenever domain boundaries, dependencies, or infrastructure change.
- Document every new environment variable in `.env.example` with a safe placeholder and comment.
- Record phase completion reports honestly in `docs/`, listing exact validations executed and environment limitations.

---

## 10. Dependency Management

- **Python:** Use **`uv`** exclusively (`pyproject.toml` + committed `uv.lock`). Keep optional heavy dependencies in optional extras until needed.
- **JavaScript/TypeScript:** Use **`pnpm`** exclusively (`pnpm-lock.yaml`).
- Do not add dependencies just for popularity; justify every new runtime package.
- Run dependency audits (`pip-audit`, `pnpm audit`) regularly in CI.

---

## 11. Definition of Done (Live-Product Contract)

A feature is **not done** because its UI renders. Every feature must have:

1. Actual working implementation (no placeholders presented as finished).
2. Correct server-side business logic.
3. Backend API integration.
4. Database persistence where applicable.
5. Proper error handling and honest `UNAVAILABLE` states.
6. Security and input validation.
7. Automated tests executed and passing.
8. Verifiable acceptance criteria and provenance labeling (`LIVE` / `VERIFIED` / `INFERRED` / `DEMONSTRATION` / `UNAVAILABLE`).

---

## 12. Mandatory Zero-Fabrication & Live Data Integrity Contract

This contract is a permanent project-wide invariant across every phase of BLOCKTRACE AI:

1. **Blockchain data:** Balances, transactions, timestamps, hashes, blocks, and fund-flow graphs must originate from actual retrieved blockchain data. Never fabricate transactions to populate graphs.
2. **Exchange attribution:** Never randomly assign exchange names or assume ownership from a transaction hop alone. Every attribution must include source, retrieval timestamp, confidence, and limitations.
3. **AI intelligence:** Agents operate strictly on retrieved evidence. Hypotheses must stay distinguishable from verified facts; AI may never invent hashes, addresses, or exchange identities. Missing evidence must be reported honestly.
4. **Dashboard data:** All dashboard statistics come from persisted database records or explicitly identified external sources. Never hardcode fake case counts, fraud amounts, alerts, or risk metrics.
5. **Demonstration data:** Synthetic fixtures are allowed only in automated tests or explicitly isolated demonstration modes, and every such record must carry the `DEMONSTRATION` provenance label. Demonstration records must never silently enter live investigations.
6. **Canonical provenance classifications:** Reuse `ProvenanceStatus` (`LIVE`, `VERIFIED`, `INFERRED`, `DEMONSTRATION`, `UNAVAILABLE`) from `apps/api/app/core/provenance.py` and `@blocktrace/shared-types`. Do not create duplicate provenance enums.
7. **API & infrastructure failures:** When a provider or service is unavailable, surface an accurate error/degraded state, record the failure, preserve existing investigation data, and never silently substitute fake data.
