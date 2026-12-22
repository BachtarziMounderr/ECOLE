# CLAUDE.md — Lingua AI

Multi-tenant language-learning SaaS (Algeria; schools + autonomous learners; EN & DE at launch).
Communicate with the PO in **French**; code, identifiers, commits in **English**.

## Sources of truth (read before any phase)
1. `docs/source/CAHIER DES CHARGES V1.docx.pdf` (text: `docs/source/CAHIER_DES_CHARGES_V1.txt`) — the spec, 45 sections.
2. `docs/DECISIONS.md` — validated decisions (PO) and CTO decisions. Never contradict; add a new dated entry to change.
3. `docs/REQUIREMENTS_MATRIX.md` — every requirement (REQ-*) with status, files, tests.

## Session start checklist
Read this file → `docs/HANDOFF.md` (full handoff) → `docs/PROGRESS.md` → latest `docs/DECISIONS.md` entries → `git status`/`git log` → next unfinished task in `docs/ROADMAP.md` → run the test suites to detect regressions → resume.

## Non-negotiable rules
- Never remove, simplify or change a spec feature without PO approval. Separate spec requirements from recommendations.
- Authorization is server-side: deny by default; check role → permission → tenant (`school_id` from token, never from request) → assignment/ownership. Out-of-scope resources return 404.
- Every school-scoped table has `school_id` + RLS policy; every new endpoint gets a cross-school IDOR test.
- Teachers see **Parcours 1 data of their own classes only**, never AI conversations (DEC-007).
- LLM output is untrusted: validate with Pydantic schemas; scores, levels, SRS and permissions are computed by backend code. The AI never writes to the DB.
- No paid AI calls in automated tests — use `MockProvider`. Real AI = Gemini (DEC-068): `LLM_PROVIDER=auto` + `GEMINI_API_KEY` in `.env`; free tier = demo data only. No secrets in Git or frontend; `.env.example` only.
- Offline results are append-only events with client UUIDs; server replays them (no overwrite conflicts).
- Pure domain logic (`apps/api/app/domain/`: srs, scoring, leveling, bridge, placement) has no I/O and an injected clock; TDD.
- Thresholds/windows (70/90/50 %, 5 lessons, 3 conversations) live in `platform_settings`, never hard-coded.
- Every interactive UI element works or is clearly marked unavailable. WCAG 2.2 AA. CSS logical properties (RTL-ready).
- Never claim a test passed without running it. A feature is "Validé" only after tests + review; update the matrix.
- No real deployment, paid service, plugin install or destructive operation without PO approval.

## Stack (DEC-031)
API: Python 3.12+, FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2, arq/Redis, Argon2id, uv, Ruff, mypy strict, Pytest.
Web: React 19 + TS 6.0 (not 7: typescript-eslint) + Vite 8 SPA/PWA, TanStack Router/Query, Tailwind, shadcn/ui, Zod, Dexie, Workbox, i18next, Vitest, Playwright.
Infra: PostgreSQL 17, Redis 7, SeaweedFS (S3), Mailpit, Caddy, Docker Compose, GitHub Actions.

## Layout
`apps/api` (core/, domain/, integrations/, modules/<domain>/{models,schemas,repository,service,router,policies}.py, prompts/, workers/, migrations/, seeds/, tests/) · `apps/web/src` (routes/{student,teacher,admin,superadmin,auth}, features/, components/ui/, lib/) · `packages/api-client` (generated) · `infra/` · `docs/`.

## Commands
Host ports: web 8088, Postgres 55432 by default (8080/5432 are used by the PO's local Apache/Postgres — never stop them). If Windows reserves the 55432 range, set `POSTGRES_HOST_PORT` in `.env` and the DB URLs in `apps/api/.env` (this machine: 54329).
- Infra only: `docker compose up -d` · full stack: `docker compose --profile app up -d --build` → http://localhost:8088 (Mailpit UI :8025, S3 :8333)
- API (in `apps/api`): `uv run pytest` · `uv run ruff check . && uv run ruff format --check .` · `uv run mypy app` · migrations `uv run alembic upgrade head` · demo data `uv run python -m app.seeds.demo --reset` (password `Lingua-Demo-2026`, see README); demo courses from the PO's PDFs (stack running) `uv run python -m app.seeds.pdf_courses --pdf-dir ../..`
- Typed client: `pnpm gen:api` after any API schema change (regenerates `packages/api-client`).
- Web (root): `pnpm lint:web` · `pnpm typecheck:web` · `pnpm test:web` · `pnpm build:web` · `pnpm e2e` (needs full stack **on the mock AI**: `LLM_PROVIDER=mock docker compose --profile app up -d api worker` first; global setup refuses a real provider; restart without the prefix to go back to Gemini; then rerun `app.seeds.pdf_courses`, the E2E reset wipes the demo)
- Local `.env` is generated from `.env.example` with random secrets; never commit it.

## Docs map
HANDOFF · PRODUCT_SPEC · USER_FLOWS · ARCHITECTURE · DATABASE_SCHEMA · RBAC_MATRIX · API_SPEC · AI_ARCHITECTURE · SRS_ALGORITHM · OFFLINE_SYNC · SECURITY · DESIGN_SYSTEM · TEST_PLAN · ROADMAP · PROGRESS · DECISIONS · KNOWN_ISSUES (all in `docs/`).

## Definition of done (per feature)
Requirement reread → acceptance criteria → tests first where logic exists → backend + permissions → UI wired to API → error cases → tests run green → independent review (security review for sensitive code) → docs + matrix + PROGRESS updated → coherent commit (if authorized).
