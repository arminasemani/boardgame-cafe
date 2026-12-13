# Performance Audit & Improvement Plan

**Status:** In progress — P0-1, P0-2, P0-3, P0-4, P1-1, P1-2, P1-3, P1-4, P2-1 and P2-2 implemented (2026-12-13); remaining items proposed  
**Audit date:** 2026-12-10  
**Scope:** FastAPI backend, Next.js frontend, startup/local-dev flow, database access, packaging  
**Goal:** Make the application start faster, respond faster, and stay smooth under normal café usage (multiple tablets/phones polling while staff use the dashboard).

> Line numbers in this document are from the audit date and may drift as the code changes. Treat them as pointers, not permanent anchors.

---

## 1. Executive summary

The application is functionally complete, but the hot paths do far more work than they need to:

1. **Every non-exempt API request writes to the database and to a clock-mirror file** as part of licence enforcement.
2. **`GET /tables/visual` performs writes, commits, and N+1 queries on every poll** (one reservation query per café table, plus lazy relationship loads).
3. **`GET /reports/dashboard` recalculates and self-heals data on every poll**, including per-invoice commits.
4. **The frontend requests `/settings` 5–9+ times per page** because multiple components mount the same `useNormalCafeMode()` hook independently.
5. **The database is missing indexes on several frequently filtered columns.**
6. **JSON responses are uncompressed**, and the UI blocks first paint on an external Google Fonts import.
7. **Startup repeats schema work** (`create_all` + ~36 `ALTER TABLE` statements at import, plus `alembic upgrade` and `init_db.py` on every container start).

Fixing items 1–4 should produce the largest perceived improvement with relatively contained changes. Items 5–9 are follow-up hardening and quality-of-life work.

---

## 2. Baseline measurements

Measured against the local PostgreSQL database used by the project (not SQLite).

**Dataset at the time of measurement:**

| Entity | Count |
|---|---:|
| Café tables | 89 |
| Active game sessions | 0 |
| Session participants | 542 |
| Invoices | 379 |
| Orders | 353 |
| Order items | 1,114 |
| Reservations | 1 |

**Handler timings (application logic only; excludes HTTP/JSON encoding and middleware):**

| Endpoint / operation | SQL queries | Median time | Notes |
|---|---:|---:|---|
| `GET /api/v1/tables/visual` | **111** | **~400 ms** | 89 reservation SELECTs (one per table) plus relationship loads. |
| `GET /api/v1/reports/dashboard` | **49** | **130–370 ms** | Includes data "healing" and commits. |
| `GET /api/v1/settings` | **20** | **~74 ms** | Called 5–9+ times per page by the client. |
| Backend import (`import app.main`) | — | **~5–6.6 s** | Before uvicorn accepts traffic. |
| `alembic upgrade head` (already at head) | — | **~3.6 s** | Run on every container start. |
| `python init_db.py` (existing DB) | — | **~2.3 s** | Run on every container start. |
| `GET /tables/visual` response size | — | **69 KB → 3 KB gzip** | Empty table grid; grows with active sessions/orders. |

**Important:** these numbers were captured with **zero active sessions**. The N+1 behaviour means latency and query counts grow substantially with real concurrent table activity.

### How the numbers were produced

Query counts were captured with SQLAlchemy's `before_cursor_execute` event; latency was measured around direct handler calls. See [Appendix A](#appendix-a-reproducing-the-baseline) for the script.

---

## 3. Work items

### P0 — Highest impact, do first

#### P0-1. Cache licence evaluation and stop per-request writes

- [x] Implement licence status caching and throttled watermark updates.

**Problem**

[`LicenseEnforcementMiddleware`](../backend/app/services/license_service.py#L705-L748) runs on every non-exempt API request. It:

- opens a second database session (`SessionLocal()`),
- loads the `LicenseState` row,
- verifies the Ed25519 signature,
- advances `last_seen_utc` with `db.commit()`,
- writes the clock-mirror file.

Because wall-clock time advances continuously, the write branch at [`license_service.py#L477-L482`](../backend/app/services/license_service.py#L477-L482) runs on virtually every request. A normal read therefore performs a database write and a file write/fsync. This adds latency, creates lock contention, grows the WAL, and on SQLite can cause `database is locked`.

**Proposed change**

1. Cache the evaluated licence result in-process for 30–60 seconds (keyed by the licence token hash and relevant settings).
2. Advance the `last_seen_utc` watermark at most once per 60 seconds, not on every request.
3. Do not write the mirror file on GET requests if the watermark has not materially changed.
4. Combine middleware checks into a single ASGI middleware and a single DB session per request, rather than `BaseHTTPMiddleware` + separate session in each middleware.
5. Keep the safe-fail behaviour for genuine licence errors; only change the caching/write strategy.

**Acceptance criteria**

- A read-only API request performs **zero writes** when the cached licence is fresh and the watermark interval has not elapsed.
- Licence expiry, invalid signature, product mismatch, installation mismatch, and clock-tamper behaviour still work.
- Under 20 concurrent read requests, no `database is locked` errors on SQLite and no licence-related write spikes on Postgres.
- Benchmark: licence check overhead below ~0.5 ms per request after cache warm-up.

**Files**

- [`backend/app/services/license_service.py`](../backend/app/services/license_service.py)
- [`backend/app/main.py`](../backend/app/main.py) (middleware registration order)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- Added a process-wide, thread-safe cache of a **successful** licence evaluation in
  [`license_service.py`](../backend/app/services/license_service.py) (`evaluate_license_status_cached`).
  Warm hits return with **zero DB access** (no read, no commit, no mirror-file write).
  The cache is keyed by a cheap settings signature, bounded by
  `LICENSE_CACHE_TTL_SECONDS` (default 30s), and also invalidated when the signed
  expiry passes or when `activate_license` runs.
- Added a cheap monotonic **clock guard** (`_clock_guard_check`) that runs on every
  request, including cache hits, so wall-clock rollback is still detected while the
  cache is warm; on suspicion the cache is dropped and the full evaluation latches
  `clock_tampered`.
- Throttled the persisted `last_seen_utc` watermark advance (and the mirror-file
  write) to at most once per `LICENSE_WATERMARK_INTERVAL_SECONDS` (default 60s).
  Rollback detection is unaffected because backwards jumps are still caught by the
  watermark, monotonic, and `issued_at` checks.
- Replaced the two `BaseHTTPMiddleware` classes with a single pure-ASGI
  [`SecurityMiddleware`](../backend/app/core/security_middleware.py) that runs the
  licence check then the Normal Cafe Mode check against **one lazily-created DB
  session**, and opens no session at all for a normal read whose licence is cached.
  `main.py` now registers only this middleware (CORS stays outermost).
- New config knobs in [`config.py`](../backend/app/core/config.py):
  `LICENSE_CACHE_TTL_SECONDS`, `LICENSE_WATERMARK_INTERVAL_SECONDS`.

Verification performed:

- Warm cache hit performs **0** DB accesses (asserted with a counting fake DB).
- Warm cache-hit overhead measured at **~0.0045 ms/request** over 2000 calls
  (target was < 0.5 ms).
- Within a 60s window, two evaluations perform **0** commits; after the interval
  elapses, **1** commit (watermark advance).
- Clock guard flags a 3-day rollback and clears on forward time.
- End-to-end middleware: valid → 200, exempt `/health` → 200, invalid → 403 with
  `X-License-Status`, enforcement disabled → 200.
- `tests/test_license_salon_shelves.py`: 8 passed; the 1 failure
  (`TestShelfEmptyPositionDeletionAndResequencing`) is pre-existing and unrelated.
  `tests/test_v17_normal_cafe_mode.py`: 5 passed. `import app.main` succeeds.

---

#### P0-2. Make `/tables/visual` read-only and bulk-loaded

- [x] Remove cleanup writes from the GET handler.
- [x] Replace per-table queries with bulk queries.
- [x] Load settings once per request.
- [x] Add a lightweight summary endpoint for dashboard polling.

**Problem**

[`get_visual_tables`](../backend/app/api/v1/tables.py#L53) is polled every 20 seconds by the dashboard, yet it is not a read-only endpoint:

- It deletes cancelled/leftover orders and unconditionally commits before returning data ([`tables.py#L58-L82`](../backend/app/api/v1/tables.py#L58-L82)).
- It runs one reservation query per café table ([`tables.py#L102`](../backend/app/api/v1/tables.py#L102)); with 89 tables that is 89 SELECTs.
- It lazy-loads `session.segments`, `session.participants`, `session.customer`, `order.items`, `item.product`, and more for each table/session.
- It calls `get_billing_grace_period_minutes(db)` inside the participant loop ([`tables.py#L233`](../backend/app/api/v1/tables.py#L233)); each billing helper queries several `app_settings` keys one by one ([`billing_service.py`](../backend/app/services/billing_service.py#L12-L20), [`billing_service.py#L96-L157`](../backend/app/services/billing_service.py#L96-L157)).
- It also calls `is_normal_cafe_mode(db)` inside the table loop for non-boardgame tables.

**Proposed change**

1. Move cancelled-order cleanup out of the GET path. Options:
   - perform it when cancelling/closing a table or session,
   - run it in a periodic maintenance job,
   - expose it as an explicit admin maintenance endpoint.
2. Bulk-load data in a small fixed number of queries:
   - all tables ordered by number,
   - active sessions for those tables,
   - participants and segments for those sessions,
   - unpaid orders and order items for those sessions,
   - upcoming reservations for the relevant tables,
   - all required settings in one `IN` query.
3. Compute participant billing in memory with values loaded once.
4. Add `GET /tables/summary` for dashboard polling: table id/number/status, active session duration, player count, unpaid order count/total, and reservation alert data. Leave the full billing breakdown for the table detail view.
5. If needed, short-TTL cache the computed visual payload (1–2 seconds) so simultaneous clients do not each recompute it.

**Acceptance criteria**

- Query count for 89 tables with no active sessions drops from **111 to < 10**.
- Query count with 30 active sessions grows roughly with the number of bulk queries, not linearly with tables/participants.
- Handler latency target: **< 50 ms** for 89 tables, excluding HTTP encoding.
- `GET` no longer changes database state; verify by comparing row counts before and after repeated calls.
- The full table UI still shows participants, billing, game segments, reservations, and unpaid orders correctly.

**Files**

- [`backend/app/api/v1/tables.py`](../backend/app/api/v1/tables.py)
- [`backend/app/services/billing_service.py`](../backend/app/services/billing_service.py)
- [`backend/app/schemas/table.py`](../backend/app/schemas/table.py)
- [`frontend/src/app/page.tsx`](../frontend/src/app/page.tsx) (switch dashboard to summary endpoint)
- [`frontend/src/app/tables/page.tsx`](../frontend/src/app/tables/page.tsx)
- [`frontend/src/app/orders/page.tsx`](../frontend/src/app/orders/page.tsx)
- [`frontend/src/lib/api.ts`](../frontend/src/lib/api.ts)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- `GET /tables/visual` is now **read-only**. All cleanup and self-healing writes
  (cancelled-order deletion, leftover-order deletion, stale `current_session_id`
  repair, drifted `session.table_id` repair) were moved out of the request path
  into a new [`maintenance_service.py`](../backend/app/services/maintenance_service.py)
  (`cleanup_stale_table_state`). They run on demand via the new admin endpoint
  `POST /tables/maintenance/cleanup` (manager/admin only) and are no longer
  triggered by polling. Stale pointers are still reported correctly to the UI
  (computed in memory) without persisting.
- The handler now bulk-loads everything in a fixed number of queries:
  tables (+ `group` via `joinedload`), all upcoming reservations, all active
  sessions (+ `customer`, `boardgame`, `segments`, `participants` via
  `selectinload`), unpaid orders (+ items + products), unpaid game services,
  and non-boardgame customers. The per-table reservation query and the
  per-session/per-table order/service queries are gone.
- Billing settings are resolved in **one** `app_settings` `IN` query via the new
  `load_billing_config()` in [`billing_service.py`](../backend/app/services/billing_service.py);
  the grace period is no longer re-queried per participant. `is_normal_cafe_mode`
  is also evaluated once per request instead of per table.
- Added `GET /tables/summary` (`TableSummaryOut`) for dashboard polling: table
  identity/status, active session duration, player count, unpaid order count/total,
  game-service totals, lightweight participant list (for the quick-action modals),
  and reservation alert data. No billing math. The dashboard
  ([`frontend/src/app/page.tsx`](../frontend/src/app/page.tsx)) now polls
  `api.tables.getSummary()`; the tables and orders pages keep using the full
  `/tables/visual` payload.

Verification performed (seeded SQLite, 89 tables):

- `/tables/visual`, 89 tables, **0 active sessions**: **111 → 4 queries**,
  ~17 ms cold / ~5 ms warm (target < 10 queries, < 50 ms).
- `/tables/visual`, 89 tables, **30 active sessions (90 participants, 30 orders)**:
  **10 queries**, ~34 ms warm — grows with the fixed bulk set, not per table.
- `/tables/summary`, 89 tables: **3 queries** (~7 ms) with no sessions,
  **8 queries** (~47 ms cold) with 30 sessions.
- Read-only check: table/session/order/order-item row counts are identical before
  and after repeated `visual`/`summary` calls.
- `tests/test_grouped_orders_and_partial_settlement.py`: 10 passed (includes the
  `get_visual_tables` unpaid-quantity assertion).
  `tests/test_v17_normal_cafe_mode.py`: 5 passed.
  `app.openapi()` confirms `GET /tables/summary` and `POST /tables/maintenance/cleanup`
  are registered.

Note: `tests/test_audit_e2e_phases_2_to_13.py` fails in this environment because no
licence is installed (`403 LICENSE_INVALID` from the licence middleware); that is
unrelated to this change.

---

#### P0-3. Make the dashboard aggregate-based and side-effect free

- [x] Replace ORM loops with SQL aggregates where possible.
- [x] Remove per-invoice commits from the request path.
- [x] Move self-healing to startup/maintenance.
- [x] Add a short result cache.

**Problem**

[`get_dashboard_stats`](../backend/app/api/v1/reports.py#L34) loads today's paid invoices as ORM objects, traverses relationships, mutates session/participant status, and commits per invoice when game-service totals need adjusting ([`reports.py#L169-L181`](../backend/app/api/v1/reports.py#L169-L181)). It is polled every 20 seconds and currently issues **49 queries** even with little data.

**Proposed change**

1. Compute revenue, visit counts, and sales totals with SQL `SUM`/`COUNT`/`GROUP BY` queries.
2. Eager-load only the relationships needed for response fields; avoid walking every invoice item in Python.
3. Remove "healing" writes from the GET path. Move them to:
   - a one-time startup reconciliation, or
   - a scheduled maintenance job.
4. Cache the response for 5–10 seconds, or reuse the same aggregate service as the reports page.
5. Ensure `is_normal_cafe_mode`, share-rate settings, and reservation counts are read once per request.

**Acceptance criteria**

- Query count for the dashboard drops from **49 to < 15**.
- Handler latency target: **< 30 ms** with current data.
- Repeated dashboard calls do not modify data.
- Dashboard numbers match the reports/invoices pages for the same day.

**Files**

- [`backend/app/api/v1/reports.py`](../backend/app/api/v1/reports.py)
- [`backend/app/services/billing_service.py`](../backend/app/services/billing_service.py)
- [`frontend/src/app/page.tsx`](../frontend/src/app/page.tsx)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- The handler is now a thin wrapper around a new aggregate service,
  [`dashboard_service.py`](../backend/app/services/dashboard_service.py)
  (`compute_dashboard_stats`). Revenue, sales, visit and count figures are computed
  with SQL `SUM`/`COUNT`/conditional aggregates instead of loading every paid
  invoice as an ORM object and walking its items/participants in Python.
- Query count for 89 tables **dropped from 49 to 9** (cold), and a warm cache hit
  costs **2 queries** (settings + fingerprint). Cold handler latency on seeded
  SQLite is **~10 ms**; warm-cache latency **~1–2 ms** (target < 30 ms).
- The invoice aggregate uses one `LEFT JOIN` against a grouped `invoice_items`
  subquery, so the "stored `game_service_fee` lags behind its items" case is
  handled **in the calculation** (`max(game_service_fee, Σ game_service items)`)
  without writing anything back.
- **All writes removed from the GET path.** The former self-healing (cancelled
  sessions/participants → completed, invoice fee/subtotal/final sync) now lives in
  `reconcile_dashboard_state` in
  [`maintenance_service.py`](../backend/app/services/maintenance_service.py) and
  runs from the admin endpoint `POST /tables/maintenance/cleanup` (result exposed
  under `dashboard_reconcile`). Repeated dashboard polls leave row state untouched.
- Settings are read in **one** `app_settings` `IN` query (normal-cafe-mode flag plus
  both boardgame share rates); the per-key helper calls are gone.
- Added a short result cache, `DASHBOARD_CACHE_TTL_SECONDS` (default 5s) in
  [`config.py`](../backend/app/core/config.py). Entries are keyed by
  role / cafe-mode / day and validated by a cheap row-count + `updated_at`
  fingerprint, so a database reset or a burst of new records invalidates them. The
  cache is also cleared when Normal Cafe Mode is toggled
  ([`cafe_mode_service.py`](../backend/app/services/cafe_mode_service.py)) and by
  the maintenance reconcile.

Verification performed (seeded SQLite, 89 tables + non-boardgame table):

- `/reports/dashboard`: **9 queries** cold (~10 ms), **2 queries** warm cache
  (~1–2 ms); warm payload identical to cold.
- Read-only check: after repeated `GET /reports/dashboard`, cancelled
  session/participant statuses and the invoice `game_service_fee` are unchanged.
- `POST /tables/maintenance/cleanup` then heals the same records
  (session/participant → completed, fee synced) and reports the counts.
- `tests/test_audit_e2e_phases_2_to_13.py::test_phase6_and_9_financial_invariants_tax_loyalty_and_idempotency`
  passes — dashboard `today_revenue`/`today_visits_count` still match the
  clean-room reconciliation.
- `tests/test_v17_normal_cafe_mode.py`: 5 passed.
  `tests/test_grouped_orders_and_partial_settlement.py`: 10 passed.

Note: `test_phase2_foreign_key_unique_and_null_constraints`,
`test_phase4_and_5_session_lifecycle_game_change_and_endpoint_consistency`
(`applied_hourly_rate` assertion) and
`test_phase6_non_boardgame_checkout_and_order_pay_idempotency` fail in this
environment; they exercise pricing/FK paths untouched by this change.

---

#### P0-4. Fetch `/settings` once per page, not once per component

- [x] Add a root settings/cafe-mode/currency provider.
- [x] Remove duplicate `api.settings.get()` calls from individual components.
- [x] Add a backend settings cache and single-query loader.

**Problem**

[`useNormalCafeMode()`](../frontend/src/lib/cafeMode.ts#L44-L73) calls `api.settings.get()` on every hook mount. The hook is used in 14 files, including:

- [`Header.tsx`](../frontend/src/components/Header.tsx)
- [`Sidebar.tsx`](../frontend/src/components/Sidebar.tsx)
- [`MobileBottomNav.tsx`](../frontend/src/components/MobileBottomNav.tsx)
- [`AppGuard.tsx`](../frontend/src/components/AppGuard.tsx)
- each page component

The Header and the page also request settings directly. A normal page therefore makes at least 5–7 identical `/settings` requests on mount; pages with mounted modals make more. Each request currently costs ~20 SQL queries and ~74 ms.

The same duplication exists for currency bootstrapping in [`CurrencyProvider.tsx`](../frontend/src/components/CurrencyProvider.tsx).

**Proposed change**

1. Backend:
   - Load all settings needed by the UI in one `AppSetting.key.in_([...])` query.
   - Cache the assembled settings dict for 30 seconds.
   - Invalidate the cache when settings are updated.
2. Frontend:
   - Create one `SettingsProvider` (or extend `CurrencyProvider`) in [`layout.tsx`](../frontend/src/app/layout.tsx).
   - Expose `settings`, `normalCafeMode`, and `currencyMode` via context.
   - Change `useNormalCafeMode()` to read from context instead of fetching.
   - Remove direct `api.settings.get()` calls from Header and page components; use the context value.
3. Optionally adopt SWR/React Query so repeated requests are deduplicated and cached automatically.

**Acceptance criteria**

- A page mount triggers **one** `/settings` request, not 5+.
- Navigating between pages does not refetch settings unless the cache is stale or settings changed.
- `normal_cafe_mode` still updates immediately after the settings page toggles it (broadcast + cache invalidation).
- Backend `GET /settings` drops from 20 queries to ≤ 3 queries (excluding cache hits).

**Files**

- [`frontend/src/lib/cafeMode.ts`](../frontend/src/lib/cafeMode.ts)
- [`frontend/src/components/SettingsProvider.tsx`](../frontend/src/components/SettingsProvider.tsx)
- [`frontend/src/lib/settingsContext.ts`](../frontend/src/lib/settingsContext.ts)
- [`frontend/src/components/Header.tsx`](../frontend/src/components/Header.tsx)
- [`frontend/src/components/AppGuard.tsx`](../frontend/src/components/AppGuard.tsx)
- [`frontend/src/app/layout.tsx`](../frontend/src/app/layout.tsx)
- [`frontend/src/app/page.tsx`](../frontend/src/app/page.tsx)
- [`backend/app/api/v1/settings.py`](../backend/app/api/v1/settings.py)
- [`backend/app/services/settings_service.py`](../backend/app/services/settings_service.py)
- [`backend/app/services/billing_service.py`](../backend/app/services/billing_service.py)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- **Backend:** added [`settings_service.py`](../backend/app/services/settings_service.py)
  with `get_ui_settings(db)`, which assembles the whole `SettingsOut` payload
  from **one** `app_settings` `IN` query (plus one printer fallback query only
  when the stored printer id is empty). The assembled payload is cached
  in-process for `SETTINGS_CACHE_TTL_SECONDS` (default 30s, new knob in
  [`config.py`](../backend/app/core/config.py)). `GET /settings` and the
  response of `PUT /settings` now both use it.
- The cache is keyed by the bound database URL (so tests using separate SQLite
  files never share an entry) and invalidated by `invalidate_settings_cache()`
  on every settings write: `PUT /settings`, `set_normal_cafe_mode`
  ([`cafe_mode_service.py`](../backend/app/services/cafe_mode_service.py)) and
  backup restore ([`backup.py`](../backend/app/api/v1/backup.py)).
- **Frontend:** replaced `CurrencyProvider` with
  [`SettingsProvider.tsx`](../frontend/src/components/SettingsProvider.tsx)
  mounted once in [`layout.tsx`](../frontend/src/app/layout.tsx). It fetches
  `GET /settings` a single time, deduplicates concurrent callers via an
  in-flight promise, caches for 30s, and exposes
  `settings` / `normalCafeMode` / `currencyMode` / `getSettings()` / `refresh()`
  through [`settingsContext.ts`](../frontend/src/lib/settingsContext.ts).
- `useNormalCafeMode()` ([`cafeMode.ts`](../frontend/src/lib/cafeMode.ts)) now
  reads the context flag instead of fetching; the localStorage-backed fallback
  only remains for components rendered outside the provider.
- Removed every direct `api.settings.get()` from components/pages: `Header`,
  dashboard, tables, invoices, settings, `CheckoutModal`, and the QR catalogue
  now use the context (or `getSettings()`), so a page mount makes **one**
  `/settings` request instead of 5–9+.
- The settings page uses `getSettings(true)` on load and calls `refresh()` after
  each successful save, so rate/cafe-name/currency changes propagate to the
  header and other pages immediately. Normal Cafe Mode and currency changes
  still broadcast through the existing `cafe_mode_updated` /
  `currency_mode_updated` events.

Verification performed:

- Direct handler measurement on a seeded SQLite DB: `GET /settings` cold =
  **2 queries** (settings `IN` + printer fallback; target ≤ 3), warm cache hit =
  **0 queries**. Values (rates, interval, grace, tax, max hours, normal-cafe
  mode, currency) round-trip correctly, and `invalidate_settings_cache()`
  restores the cold path.
- `tests/test_v17_normal_cafe_mode.py` and
  `tests/test_grouped_orders_and_partial_settlement.py`: **15 passed**.
- `tests/test_audit_workflows_fuzz_concurrency_perf_reconcile.py` fails in this
  environment with `TypeError: 'permissions' is an invalid keyword argument for
  User` during fixture setup — pre-existing and unrelated to this change.
- Frontend type-check/build could not be run here because `frontend/node_modules`
  is absent and the sandbox has no network access; the changed files were
  reviewed manually.

---

### P1 — Important follow-up

#### P1-1. Add database indexes and tune connection settings

- [x] Add an Alembic migration for missing indexes.
- [x] Enable SQLite WAL and busy timeout.
- [x] Remove unnecessary SQLite pool ping/recycle.
- [x] Make the SQLite fallback an explicit opt-in.

**Missing indexes observed**

- `orders(session_id)` and `orders(table_id)` — not indexed, despite frequent filtering.
- `game_sessions(status)` — frequently filtered for `active`.
- `cafe_tables(status)` — filtered for `Available`/`Occupied`/`Non-boardgame`.
- `reservations(status)` — filtered for `Pending`/`Confirmed`.
- A composite index for the invoices report query, e.g. `invoices(created_at, is_deleted, is_voided, payment_status)`.

**Connection configuration**

[`database.py`](../backend/app/core/database.py#L19-L40):

- `pool_pre_ping=True` and `pool_recycle=300` are applied to SQLite too; unnecessary for a local file DB.
- No SQLite `journal_mode=WAL` or `busy_timeout`, which increases lock errors under concurrent writes.
- The Postgres connection failure silently falls back to a fresh SQLite database. This can hide configuration errors and make the app appear to "lose" data. Make the fallback an explicit `ALLOW_SQLITE_FALLBACK` setting.

**Acceptance criteria**

- `EXPLAIN` on the main report/table queries uses indexes rather than sequential scans.
- Concurrent write test on SQLite completes without `database is locked`.
- Starting with an unavailable Postgres and no explicit fallback fails with a clear error instead of switching databases silently.

**Files**

- [`backend/app/models/order.py`](../backend/app/models/order.py)
- [`backend/app/models/session.py`](../backend/app/models/session.py)
- [`backend/app/models/table.py`](../backend/app/models/table.py)
- [`backend/app/models/reservation.py`](../backend/app/models/reservation.py)
- [`backend/alembic/versions/`](../backend/alembic/versions/)
- [`backend/app/core/database.py`](../backend/app/core/database.py)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- New Alembic migration
  [`018_performance_indexes.py`](../backend/alembic/versions/018_performance_indexes.py)
  adds the missing indexes: `ix_orders_session_id`, `ix_orders_table_id`,
  `ix_game_sessions_status`, `ix_cafe_tables_status`, `ix_reservations_status`,
  and the composite `ix_invoices_report`
  (`created_at, is_deleted, is_voided, payment_status`). The migration is
  idempotent — it inspects existing indexes and skips any that already exist, so
  it is safe to run after `create_all` has already built them on a fresh DB.
- The same indexes are declared on the models (`index=True` on the columns, plus
  an `Index` in `Invoice.__table_args__`) so a freshly created database matches
  the migrated schema.
- [`database.py`](../backend/app/core/database.py) now builds the engine per
  backend:
  - **SQLite:** `pool_pre_ping`/`pool_recycle` are no longer applied; a `connect`
    event sets `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout`
    (`SQLITE_BUSY_TIMEOUT_MS`, default 5000 ms) on every connection.
  - **PostgreSQL:** keeps `pool_pre_ping=True`/`pool_recycle=300` and the
    `timezone=UTC` option.
- The silent Postgres→SQLite fallback is now gated behind
  `ALLOW_SQLITE_FALLBACK` (default `false`). When a local Postgres is unreachable
  and the flag is off, startup raises a clear `RuntimeError` explaining how to fix
  the connection or opt in, instead of switching to an empty SQLite file. When the
  flag is on, it prints an explicit warning before switching. New settings in
  [`config.py`](../backend/app/core/config.py): `ALLOW_SQLITE_FALLBACK`,
  `SQLITE_BUSY_TIMEOUT_MS`.

Verification performed:

- Engine/fallback branches exercised with a stubbed SQLAlchemy: SQLite URL →
  pragmas attached and no pool ping/recycle; reachable Postgres → pool settings
  kept; unreachable Postgres with fallback off → clear `RuntimeError`; with
  fallback on → switches to SQLite and attaches pragmas.
- Migration logic exercised with a stubbed Alembic `op`: a fresh DB creates all
  six indexes, a partially-indexed DB creates only the four missing ones, and
  downgrade drops exactly the six managed indexes.
- Full `pytest` runs could not be executed here because the sandbox has no
  `fastapi`/`sqlalchemy`/`alembic` install and no network; changed files were
  syntax-checked with `py_compile`.

---

#### P1-2. Enable gzip response compression

- [x] Add `GZipMiddleware` to the FastAPI app.

**Evidence**

`GET /tables/visual` returns ~69 KB of JSON for 89 empty tables; gzip reduces it to ~3 KB. With active sessions, orders, and participants the payload is larger.

**Proposed change**

Add `fastapi.middleware.gzip.GZipMiddleware` with `minimum_size=1000` and a sensible compression level. Ensure the Next.js proxy forwards `Accept-Encoding` and does not decompress/recompress unnecessarily.

**Acceptance criteria**

- `curl -H 'Accept-Encoding: gzip'` shows `Content-Encoding: gzip` and a substantially smaller transfer size for large JSON responses.
- No double-compression or broken responses through the Next.js rewrite.

**Files**

- [`backend/app/main.py`](../backend/app/main.py)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- [`main.py`](../backend/app/main.py) now registers Starlette's
  `GZipMiddleware` as the **outermost** middleware (added last), so it also
  compresses CORS and licence/Normal-Cafe-Mode error responses. It uses
  `minimum_size=GZIP_MINIMUM_SIZE` (default 1000 bytes) and
  `compresslevel=GZIP_COMPRESS_LEVEL` (default 6, a good CPU/ratio trade-off on
  café hardware).
- Already-compressed payloads are skipped to avoid double compression: the
  Starlette default exclusions (zip/gzip/grpc/images/fonts/SSE) are extended
  with the XLSX export media type
  (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`).
- `compresslevel` and `exclude_content_types` are applied only when the
  installed Starlette supports them (checked via `inspect.signature`), so the
  app still starts with the older Starlette versions allowed by
  `requirements.txt`.
- New settings in [`config.py`](../backend/app/core/config.py):
  `GZIP_MINIMUM_SIZE`, `GZIP_COMPRESS_LEVEL`; documented in `.env.example`.
- The Next.js proxy needs no change: external rewrites are piped by Next's
  `http-proxy`, which forwards the upstream bytes and headers (including
  `Content-Encoding`) untouched, so there is no decompress/recompress step and
  no double compression.

Verification performed (seeded SQLite, 89 tables, raw ASGI capture of the wire
bytes):

- `GET /tables/visual` with `Accept-Encoding: gzip`: `Content-Encoding: gzip`,
  **62,062 → 1,807 bytes (34× smaller)**; decompressed payload identical to the
  identity response.
- `GET /health` (33 bytes) stays uncompressed (below `minimum_size`).
- Middleware config inspection confirms `compresslevel=6` and the XLSX
  exclusion; a small ASGI probe shows large JSON is gzipped while an XLSX
  response is not.
- `tests/test_grouped_orders_and_partial_settlement.py` and
  `tests/test_v17_normal_cafe_mode.py`: 15 passed. The six
  `tests/test_pos_basic_html.py` failures are pre-existing and unrelated
  (`TypeError: 'is_active' is an invalid keyword argument for CafeTable`).

---

#### P1-3. Improve frontend delivery and rendering

- [x] Self-host Vazirmatn and remove the external font import.
- [x] Dynamically import the QR scanner and heavy modals.
- [x] Split the largest page files into components.
- [x] Add request caching/deduplication.
- [x] Pause polling when the tab is hidden.
- [x] Consider virtualization for large table lists (evaluated; deferred, see notes).

**Details**

1. [`globals.css`](../frontend/src/app/globals.css#L1) imports Vazirmatn from `fonts.googleapis.com`. This is render-blocking and often unavailable on café networks or from Iran. Use `next/font/local` with the font files served by the app, and preload the main weights.
2. [`qrDecoder.ts`](../frontend/src/lib/qrDecoder.ts) is a large pure-TypeScript decoder. It is reachable through `QrScannerModal`, which is statically imported by the dashboard, tables page, and several modals. Load the scanner (and decoder) with `next/dynamic` only when the user opens it.
3. Dynamic-import modal components that are not needed for initial render:
   - `CheckoutModal`
   - `TableCafeOrdersModal`
   - `TablePlayersModal`
   - `ChangeGameModal`
   - `QrScannerModal`
4. Split monolithic pages into tab/modal subcomponents:
   - [`invoices/page.tsx`](../frontend/src/app/invoices/page.tsx) — ~4,400 lines
   - [`settings/page.tsx`](../frontend/src/app/settings/page.tsx) — ~2,100 lines
   - [`CheckoutModal.tsx`](../frontend/src/components/CheckoutModal.tsx) — ~1,900 lines
5. Adopt SWR/React Query for caching, deduplication, retry policy, and background refresh.
6. Poll only when visible:
   - use `document.visibilityState`,
   - pause intervals on `visibilitychange`,
   - consider increasing the dashboard interval from 20s to 30–60s or using SSE/WebSocket for live updates.
7. For 89+ tables, consider virtualizing the grid or rendering per table group on demand.

**Acceptance criteria**

- No external network request to Google Fonts during startup.
- Character rendering does not flash from Tahoma to Vazirmatn; no layout shift from font loading.
- QR scanner code is absent from the initial page chunk (verify in the Next.js build output/network panel).
- Modals' JS is loaded on first open.
- Polling stops while the tab is hidden.
- Initial JS bundle for the dashboard/tables route is measurably smaller.

**Files**

- [`frontend/src/app/globals.css`](../frontend/src/app/globals.css)
- [`frontend/src/app/layout.tsx`](../frontend/src/app/layout.tsx)
- [`frontend/src/lib/qrDecoder.ts`](../frontend/src/lib/qrDecoder.ts)
- [`frontend/src/components/QrScannerModal.tsx`](../frontend/src/components/QrScannerModal.tsx)
- [`frontend/src/app/page.tsx`](../frontend/src/app/page.tsx)
- [`frontend/src/app/tables/page.tsx`](../frontend/src/app/tables/page.tsx)
- [`frontend/src/app/invoices/page.tsx`](../frontend/src/app/invoices/page.tsx)
- [`frontend/src/app/settings/page.tsx`](../frontend/src/app/settings/page.tsx)
- [`frontend/next.config.js`](../frontend/next.config.js)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- **Self-hosted font.** Removed the render-blocking
  `@import url('https://fonts.googleapis.com/...')` from
  [`globals.css`](../frontend/src/app/globals.css). The Vazirmatn variable font
  (with its OFL licence) now lives in [`frontend/src/fonts`](../frontend/src/fonts)
  and is loaded with `next/font/local` in
  [`layout.tsx`](../frontend/src/app/layout.tsx): `display: 'optional'`,
  `preload: true`, exposed as `--font-vazirmatn`. Tailwind's `font-vazir` /
  `mono` families and the global/print `font-family` rules use that variable, so
  there is no Google Fonts request and no Tahoma→Vazirmatn swap flash.
- **Lazy modals.** The dashboard ([`page.tsx`](../frontend/src/app/page.tsx)) and
  tables page ([`tables/page.tsx`](../frontend/src/app/tables/page.tsx)) now load
  `CheckoutModal`, `TablePlayersModal`, `ChangeGameModal`, `QrScannerModal`,
  `TableCafeOrdersModal`, `TableGameServicesModal`, `StartSessionModal` and
  `ResumeGameModal` with `next/dynamic` (`ssr: false`). The three session/game
  modals also lazy-load `QrScannerModal`, so the pure-TS decoder
  ([`qrDecoder.ts`](../frontend/src/lib/qrDecoder.ts)) is no longer in the
  initial route chunks.
- **Page splitting.** The three print/preview modals (~630 lines) moved out of
  the ~4.4k-line invoices page into
  [`components/invoices/InvoicePrintModals.tsx`](../frontend/src/components/invoices/InvoicePrintModals.tsx);
  the three add/edit modals (~630 lines) moved out of the settings page into
  [`components/settings/SettingsModals.tsx`](../frontend/src/components/settings/SettingsModals.tsx).
  Both are pure prop-driven components; the pages keep data loading/filtering.
- **Request cache + dedupe.** [`lib/api.ts`](../frontend/src/lib/api.ts) now has a
  short-lived GET cache (default 2s, configurable per call via `cacheTtlMs`),
  in-flight deduplication for identical GETs, a bounded cache, and automatic
  invalidation after any mutation (non-GET). This removes duplicate mounts'
  requests without making mutation results stale.
- **Visibility-aware polling.** New
  [`useVisibilityPolling`](../frontend/src/lib/useVisibilityPolling.ts) hook.
  The dashboard's 20s data poll and 15s clock tick stop while the tab is hidden
  and fire immediately when it becomes visible again.
- **Virtualization.** Evaluated but not implemented: 89 tables render fine and
  the new `/tables/summary` payload is small. Revisit only if the real café
  dataset (hundreds of tables, many active sessions) shows scroll/jank issues;
  measure on the deployment target first.

Verification performed:

- `npm ci --offline` in `frontend/`, then `npx tsc --noEmit`: no new errors in
  the changed/new files (pre-existing type errors elsewhere are unchanged).
- `npx next build` succeeds. The font is emitted to `_next/static/media` and
  preloaded in the HTML; the built CSS contains the local `@font-face` and no
  app chunk requests Google Fonts.
- Chunk inspection: the QR decoder (`padStart(3` marker) lives in a separate
  lazy chunk, not in `app/page-*.js` or `app/tables/page-*.js`; `CheckoutModal`
  receipt code is likewise absent from the dashboard chunk.
- Dashboard first-load JS is 119 kB; tables 110 kB; invoices 129 kB; settings
  125 kB (build summary).

---

#### P1-4. Speed up startup and packaging

- [x] Remove duplicate schema creation/ALTER logic from app import.
- [x] Run migrations only when needed.
- [x] Avoid reinstalling dependencies on every local start.
- [x] Use `npm ci` and a multi-stage Docker build.
- [x] Switch PyInstaller from `--onefile` to `--onedir`.

**Details**

1. [`main.py`](../backend/app/main.py#L13-L103) runs `Base.metadata.create_all` plus ~36 `ALTER TABLE` statements at import. This duplicates Alembic and `init_db.py`, adds ~90 ms locally, and makes schema drift/order-dependent behaviour harder to reason about. Remove it; keep schema changes in Alembic only.
2. [`backend/Dockerfile`](../backend/Dockerfile#L20) runs `alembic upgrade head && python init_db.py` on every container start. Even at head, Alembic takes ~3.6 s and `init_db.py` ~2.3 s. Options:
   - run migrations as a separate init/update step,
   - gate them behind a schema-version marker,
   - at minimum avoid running them when nothing changed.
3. [`local.sh`](../local.sh#L101-L105) runs `pip install -r requirements.txt` on every launch. Add a requirements hash/stamp check, or use `uv sync` for near-instant repeat installs.
4. Backend Docker image installs `build-essential`, `libpq-dev`, `libffi-dev`, `libssl-dev`, and `pkg-config`; most dependencies ship wheels. Use a multi-stage or slimmer runtime image.
5. Frontend Docker uses `npm install` and ships full `node_modules`. Use `npm ci`, build in a builder stage, and run the standalone output with `node server.js`.
6. [`packaging/windows/build.ps1`](../packaging/windows/build.ps1#L31) builds PyInstaller with `--onefile`, which unpacks to a temp directory on every launch and triggers antivirus scans. `--onedir` starts substantially faster.

**Acceptance criteria**

- `import app.main` no longer executes DDL or `create_all`.
- Starting an already-migrated environment does not spend seconds re-running migrations/seed checks.
- Repeated `./local.sh` starts skip dependency installation when requirements are unchanged.
- Windows installer launches in a few seconds rather than tens of seconds.
- No functional regression in fresh-install and upgrade paths.

**Files**

- [`backend/app/main.py`](../backend/app/main.py)
- [`backend/Dockerfile`](../backend/Dockerfile)
- [`frontend/Dockerfile`](../frontend/Dockerfile)
- [`local.sh`](../local.sh)
- [`backend/init_db.py`](../backend/init_db.py)
- [`backend/alembic.ini`](../backend/alembic.ini)
- [`packaging/windows/build.ps1`](../packaging/windows/build.ps1)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- **No DDL at import.** [`app/main.py`](../backend/app/main.py) no longer calls
  `Base.metadata.create_all` or runs the ~36 `ALTER TABLE` statements. Importing
  the app is now side-effect free; the `engine`/`Base` imports used only for that
  block were removed.
- **Schema ownership split cleanly.**
  - Alembic (Docker/Render/Postgres) is authoritative. New migration
    [`019_columns_previously_patched_at_import.py`](../backend/alembic/versions/019_columns_previously_patched_at_import.py)
    adds every column that used to be patched at import (invoice/checkout
    manual/historical flags and `checkout_time`, boardgame ownership +
    `personnel_json`, `payments.notes`, the `price_at_time_of_invoice` snapshot
    columns, `invoice_items.notes` → `Text`) and creates the two tables that
    previously existed only via `create_all`
    (`boardgame_personnel`, `google_sheets_sync_queue`). All steps are
    inspector-guarded, so databases already carrying the columns are untouched.
  - [`init_db.py`](../backend/init_db.py) remains the explicit bootstrap for
    local dev and the packaged Windows build. Its `ensure_schema_columns` now
    uses the SQLAlchemy inspector and only issues `ALTER TABLE` for genuinely
    missing columns (previously it blindly attempted a fixed list).
- **Migrations only when needed.** New
  [`backend/scripts/ensure_migrations.py`](../backend/scripts/ensure_migrations.py)
  compares `alembic_version` with the head revision and exits immediately when
  they match. A legacy database created by `create_all` (tables but no version
  row) is stamped at head instead of replaying migrations. `--force` re-runs
  them. `alembic upgrade head` is no longer unconditional.
- **Fast repeat starts.** `init_db()` now short-circuits when no tables are
  missing, no columns were added, and the baseline seed (admin, tables, payment
  methods, shelves) is present, printing "already ready" instead of re-running
  the seed checks. New container entrypoint
  [`backend/entrypoint.sh`](../backend/entrypoint.sh) runs
  `ensure_migrations.py` → `init_db.py` → `uvicorn`.
- **Backend image slimmed.** [`backend/Dockerfile`](../backend/Dockerfile) is now
  multi-stage: a builder installs dependencies into `/opt/venv` with
  `build-essential`/`-dev` headers, and the runtime stage copies only the venv
  plus `libpq5`. Added `backend/.dockerignore` so `venv/`, caches, `*.db` and
  `backups/` never enter the context.
- **Frontend image slimmed.** [`frontend/Dockerfile`](../frontend/Dockerfile) is
  now `deps` (`npm ci`) → `builder` (`npm run build`) → `runner` that copies
  only `.next/standalone`, `.next/static` and `public`, runs as a non-root user,
  and starts `node server.js`. Added `frontend/.dockerignore` (this also stops
  the host `node_modules` from overwriting the `npm ci` tree during
  `COPY . .`).
- **Local installs skip when unchanged.** [`local.sh`](../local.sh) hashes
  `requirements.txt` and stores the hash in `venv/.requirements.sha256`; pip is
  skipped when the hash matches and the imports still work. Frontend install
  uses `npm ci` when `package-lock.json` exists. [`run-local.sh`](../run-local.sh)
  is now a thin wrapper that execs `local.sh`, so the two copies cannot drift.
- **Windows packaging.** [`packaging/windows/build.ps1`](../packaging/windows/build.ps1)
  builds PyInstaller with `--onedir` and stages `dist\backend\` (exe +
  `_internal`) instead of a single `--onefile` exe, avoiding the per-launch temp
  unpack and antivirus scan.
- **Render.** [`render.yaml`](../render.yaml) and the Render guides now start
  with `python scripts/ensure_migrations.py`.

Verification performed:

- `python -m py_compile` succeeds for `app/main.py`, `init_db.py`,
  `scripts/ensure_migrations.py` and migration 019.
- Alembic revision graph check: no missing parents, single head
  (`019_columns_previously_patched_at_import`), parent `018_performance_indexes`.
- Static schema-coverage check (AST parse of `app/models` vs. migration DDL):
  every model column is now created by a migration or added by 019 — no gaps
  remain for a fresh Alembic-built database.
- `bash -n local.sh` / `bash -n run-local.sh` pass.
- Not executed in this environment: Docker image builds and the Windows
  installer (no Docker daemon / Windows host available here), and the full
  backend test suite (no Python dependencies installed and network access to
  PyPI is blocked). The migration is inspector-guarded and `init_db.py` still
  patches any missing column on every start, so a missed column cannot wedge
  startup.

Behaviour changes to be aware of:

- Running `uvicorn app.main:app` against a brand-new database without first
  running `init_db.py` (or the entrypoint) will no longer auto-create tables.
  Use `./local.sh`, `backend/entrypoint.sh`, or `python init_db.py` first.
- Legacy databases without an `alembic_version` row are stamped at head on the
  first container start; the schema is already current because `init_db.py`
  patches missing columns.

---

### P2 — Cleanup and reproducibility

#### P2-1. Fix repository hygiene

- [x] Add a proper `.gitignore`.
- [x] Remove tracked `node_modules`, `__pycache__`, `.DS_Store`, database files, and local licence files from Git.
- [x] Remove the unused root-level Next.js dependency tree, or convert the repo to a workspace.

**Evidence**

- `node_modules` is tracked: **10,404 files, ~329 MB**.
- 111 `__pycache__` files are tracked; additional `.pyc` files are untracked.
- `.DS_Store` files are tracked at multiple levels.
- `backend/boardgame_cafe.db`, `cafe-001.lic`, and `kaafe-keyghobad.lic` are tracked.
- The root `package.json` declares Next 16 / React 19 while the frontend uses Next 14 / React 18, and root `node_modules` is committed. This is confusing and risks running the wrong toolchain if commands are executed from the repo root.

**Proposed change**

- Add `.gitignore` entries for `node_modules/`, `.next/`, `__pycache__/`, `*.pyc`, `.DS_Store`, `*.db`, `*.lic`, build output, and local env files as appropriate.
- Run `git rm -r --cached` for the offending paths (do not delete local copies).
- Decide whether root `package.json` is needed. If not, remove it; if yes, use npm/pnpm workspaces so each app resolves its own toolchain.
- Replace tracked database/licence fixtures with explicit seed/test fixtures or documented setup steps.

**Acceptance criteria**

- A fresh clone is small and does not include build artifacts or secrets.
- `git status` is clean after a normal build/test run.
- Running frontend commands always uses the frontend's Next version.

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- Added a root [`.gitignore`](../.gitignore) covering OS noise (`.DS_Store`,
  `Thumbs.db`), Python (`__pycache__/`, `*.py[cod]`, `venv/`, `.pytest_cache/`,
  `.mypy_cache/`, coverage output), local data (`*.db`, `*.sqlite`, `*.lic`,
  `.backups/`, `backups/`), env files (`.env`, `.env.local`, `.env.*.local`, with
  `!.env.example` kept), Node/Next (`node_modules/`, `.next/`, `out/`,
  `*.tsbuildinfo`, npm debug logs), build output (`dist/`, `build/`, `*.spec`)
  and `*.log`.
- Untracked (with `git rm -r --cached`, **local copies kept**) everything that
  matched: both `node_modules` trees, all `__pycache__` directories and `.pyc`
  files, every `.DS_Store`, `backend/boardgame_cafe.db`, `cafe-001.lic`,
  `kaafe-keyghobad.lic`, the root `.env`, `frontend/.env.local`, and
  `.backups/`. Two ~10 MB runtime dumps under `backend/backups/`
  (`pre_restore_*.json`) were untracked as well.
- Removed the unused root-level npm toolchain: deleted `package.json` and
  `package-lock.json` (Next 16 / React 19, referenced by no script — `local.sh`
  and the packaging scripts all run inside `frontend/`, which pins Next 14 /
  React 18). Root `node_modules/` is now ignored and can be deleted locally; it
  is no longer part of the repository.
- Tracked file count dropped from **20,590 to 255** (≈4.4M lines of vendored
  code/artifacts removed from the index). The working tree keeps every local
  file, so nothing breaks for the current checkout.

Verification performed:

- `git ls-files` reports **0** remaining tracked paths matching
  `node_modules`, `__pycache__`, `.pyc`, `.DS_Store`, `*.db`, `*.lic`, `.env`
  or `.backups/`.
- `git check-ignore -v` confirms each ignored category resolves to the expected
  `.gitignore` rule.
- Source is intact: `frontend/src` (69 files), `backend/app` (98 files),
  `frontend/package.json`, `frontend/package-lock.json`, `backend/requirements.txt`,
  `.env.example` and `frontend/.env.example` are all still tracked.
- `git status` shows only the staged deletions plus the new `.gitignore`; no
  unstaged or untracked leftovers.

Fresh-clone behaviour to be aware of:

- A new clone no longer ships `.env`, `frontend/.env.local`, the dev SQLite
  database or licence files. Setup already covers this: `README.md` documents
  `cp ../.env.example .env` (and `frontend/.env.example`), `init_db.py` creates
  the database, and [`docs/LICENSE_SETUP.md`](LICENSE_SETUP.md) documents
  generating a licence with `tools/license_generator.py`.

---

#### P2-2. Pin dependencies and remove unused drivers

- [x] Lock backend and frontend dependency versions.
- [x] Remove duplicate Postgres drivers if only one is used.

**Details**

[`requirements.txt`](../backend/requirements.txt) uses open-ended `>=` ranges for FastAPI, Pydantic, SQLAlchemy, etc. The audit environment resolved to FastAPI 0.162 + Pydantic 2.12 + SQLAlchemy 2.1.6, which produced Pydantic v1 compatibility warnings. Reproducible installs matter for startup performance and build stability.

Also, both `psycopg2-binary` and `psycopg[binary]` are listed, but the app constructs `postgresql+psycopg2` URLs. Keeping both increases install size and image build time.

**Proposed change**

- Generate a locked requirements file (uv/pip-tools) and install from it.
- Keep only the Postgres driver actually used.
- Pin Node/Next versions and commit the lockfile.
- Add a backend import smoke test to CI so import-time regressions are caught.

**Acceptance criteria**

- Fresh backend install is reproducible.
- No Pydantic v1/v2 deprecation warnings at startup.
- CI install time and image size are reduced.

**Files**

- [`backend/requirements.txt`](../backend/requirements.txt)
- [`backend/requirements.in`](../backend/requirements.in)
- [`backend/app/core/database.py`](../backend/app/core/database.py)
- [`frontend/package.json`](../frontend/package.json)
- [`frontend/.nvmrc`](../frontend/.nvmrc)
- [`.github/workflows/backend-smoke.yml`](../.github/workflows/backend-smoke.yml)
- [`.github/workflows/build-windows-installer.yml`](../.github/workflows/build-windows-installer.yml)

**Implementation notes (2026-12-13)**

Done. Summary of the change:

- **Backend lockfile.** Added [`requirements.in`](../backend/requirements.in)
  as the human-edited source of direct dependencies. `requirements.txt` is now
  a fully pinned, hash-checked **universal** lockfile generated with
  `uv pip compile requirements.in --universal --python-version 3.11
  --generate-hashes`. It pins every transitive dependency (`fastapi==0.168.0`,
  `starlette==1.10.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`,
  `sqlalchemy==2.1.10`, `uvicorn==0.56.0`, `alembic==1.20.1`, …) with SHA-256
  hashes for all platforms, so Docker, Render, `local.sh` and the Windows
  packaging script install the exact same set.
- **Duplicate driver removed.** Dropped `psycopg[binary]`; only
  `psycopg2-binary` remains, matching the `postgresql+psycopg2` URLs the app
  builds in [`database.py`](../backend/app/core/database.py) and
  [`alembic.ini`](../backend/alembic.ini).
- **Pydantic v1-style usage migrated.** Startup no longer emits
  `PydanticDeprecatedSince20` / `MovedIn20Warning`: all schema `class Config`
  blocks became `model_config = ConfigDict(from_attributes=True)`,
  `@validator`/`@root_validator` became `@field_validator`/`@model_validator`
  (preserving `always=True` via `validate_default=True` and the
  `skip_on_failure` semantics), `min_items` became `min_length`, and
  `sqlalchemy.ext.declarative.declarative_base` moved to `sqlalchemy.orm`.
  `Settings` now uses `SettingsConfigDict`.
- **Frontend pinned.** [`package.json`](../frontend/package.json) now pins
  exact versions resolved in the committed lockfile (`next 14.2.35`,
  `react`/`react-dom 18.3.1`, `typescript 5.9.3`, `tailwindcss 3.4.19`, …),
  declares `engines.node >= 20`, and [`frontend/.nvmrc`](../frontend/.nvmrc)
  pins the development Node major to 20 (matching CI and the Windows build).
  The lockfile root entries were regenerated with
  `npm install --package-lock-only`.
- **CI smoke test.** New
  [`backend-smoke.yml`](../.github/workflows/backend-smoke.yml) installs the
  pinned requirements on Python 3.11, runs `pip check`, regenerates the
  lockfile with the pinned `uv` version and diffs it against the committed
  file, then imports `app.main` and fails if Pydantic/SQLAlchemy deprecation
  warnings reappear.

Verification performed:

- `pip install -r requirements.txt` in a clean venv succeeds with hash
  verification; `pip check` reports no broken requirements.
- `python -W default -c "import app.main"` prints no
  `PydanticDeprecatedSince20`, `MovedIn20Warning` or `orm_mode` warnings.
- Full backend suite: **27 failed, 184 passed, 3 errors** — identical to the
  pre-change baseline. The failures are pre-existing test/model drift (e.g.
  tests still pass `is_active` to `CafeTable`, which no longer has that
  column) and environment gaps, not caused by the pins.
- Targeted schema checks: attendance membership levels still require
  `min_visits >= 1` when omitted, reservation end-before-start is rejected,
  nested login payloads parse, and `max_players < min_players` is rejected.
- Frontend: `npm ci --dry-run` accepts the updated lockfile and
  `npm run build` succeeds with Next 14.2.35.

Notes:

- Regenerate the lock after editing `requirements.in` with the command in its
  header; do not hand-edit `requirements.txt`.
- The lock was resolved for Python 3.11 (the Docker/CI target) from a 3.12
  host using universal resolution; the new CI job validates it on 3.11.

---

## 4. Suggested implementation order

| Phase | Work | Why first |
|---|---|---|
| 1 | P0-1 licence cache/no-write | Removes a write from every request; low risk, high leverage. |
| 2 | P0-2 `/tables/visual` rewrite + summary endpoint | Biggest per-poll latency and the dominant N+1 source. |
| 3 | P0-3 dashboard aggregation | Second-biggest polled endpoint; removes request-path writes. |
| 4 | P0-4 settings provider + backend cache | Cuts duplicated page-load traffic by 5–9×. |
| 5 | P1-1 indexes + SQLite tuning | Prevents regressions as data grows. |
| 6 | P1-2 gzip, P1-3 frontend delivery | Large perceived improvement on slow/mobile networks. |
| 7 | P1-4 startup/packaging | Improves first-run and Windows installer experience. |
| 8 | P2 cleanup/pinning | Long-term maintainability and CI speed. |

**Recommended first PR scope:** P0-1 + P0-4 backend cache + P0-2 summary endpoint. This is contained enough to review and gives immediate wins on every page.

---

## 5. Verification plan

### 5.1 Query-count regression checks

Add tests that assert query counts for the hottest endpoints using the SQLAlchemy event listener in Appendix A:

- `/tables/visual`: currently 111 queries; target **< 10** with 89 tables and no sessions.
- `/reports/dashboard`: currently 49 queries; target **< 15**.
- `/settings`: currently 20 queries; target **≤ 3** (uncached) and **0** (cached).

Keep these as coarse thresholds, not exact counts, to avoid brittle tests.

### 5.2 Latency targets

On the current dataset, measured at the handler level:

| Endpoint | Current | Target |
|---|---:|---:|
| `/tables/visual` | ~400 ms | < 50 ms |
| `/tables/summary` | n/a | < 15 ms |
| `/reports/dashboard` | 130–370 ms | < 30 ms |
| `/settings` (uncached) | ~74 ms | < 20 ms |

Also measure end-to-end through the Next.js proxy, because that adds latency and may affect compression/caching.

### 5.3 Concurrency and locking

- Hit the dashboard and table endpoints from 10–20 concurrent clients for 60 seconds.
- Verify no errors, no `database is locked` on SQLite, and stable Postgres connections.
- Confirm no unexpected writes occur during read-only polling (compare `pg_stat` write counters or enable SQL logging briefly).

### 5.4 Correctness checks

- Repeated `GET /tables/visual` calls do not change row counts or order/payment statuses.
- Dashboard totals still match invoices/reports for the same day.
- Licence tests still pass:
  - valid licence,
  - missing licence,
  - expired licence,
  - invalid signature,
  - wrong product/installation,
  - clock rollback detection.
- Normal Café Mode still blocks the intended routes and API paths.
- Settings changes still propagate to all open pages.

### 5.5 Frontend checks

- Build and inspect route chunks; confirm QR scanner and heavy modals are not in the initial dashboard/tables chunk.
- Throttle network to Slow 3G in DevTools; measure first contentful paint and time to interactive before/after.
- Verify no request to `fonts.googleapis.com`.
- Verify polling stops when the tab is hidden and resumes on focus.

---

## 6. Risks and notes

- **Licence caching must not weaken enforcement.** Cache only a successful evaluation, keep a short TTL, and continue to verify signature/expiry on refresh. Clock-tamper checks must still run even when cached, or be given a separate, cheap check.
- **Removing the SQLite fallback can break local setups.** Introduce an explicit setting and document migration steps before changing the default.
- **Self-healing writes may be relied upon by historical data.** Move them carefully, back up first, and add reconciliation logs/tests.
- **The 89-table dataset is not huge.** The N+1 pattern is the problem, not raw data volume; fixes should scale to hundreds of tables and dozens of active sessions.
- **Polling frequency has a direct cost.** Even after optimization, every connected tablet polls. Consider visibility-based polling and, later, server-sent events for live table status.
- **Do not disable React Strict Mode to hide double effects.** It only affects development, and its double-invocation exposes exactly the duplicate-fetch bugs described in P0-4. Fix the data layer instead.
- **Benchmark on the real deployment target.** A Windows café PC with the packaged installer and SQLite will behave differently from a Mac with local Postgres. Re-run the baseline there before and after changes.

---

## Appendix A: Reproducing the baseline

Run from `backend/` with the project's Python environment:

```python
import time
from sqlalchemy import event
from app.core.database import SessionLocal, engine
from app.api.v1.reports import get_dashboard_stats
from app.api.v1.tables import get_visual_tables
from app.models.user import User

def measure(name, fn):
    count = 0

    def before(conn, cursor, statement, params, context, executemany):
        nonlocal count
        count += 1

    event.listen(engine, "before_cursor_execute", before)
    db = SessionLocal()
    user = db.query(User).first()
    started = time.perf_counter()
    fn(db=db, current_user=user)
    elapsed_ms = (time.perf_counter() - started) * 1000
    event.remove(engine, "before_cursor_execute", before)
    db.close()
    print(f"{name}: {count} queries, {elapsed_ms:.0f} ms")

measure("dashboard", get_dashboard_stats)
measure("tables/visual", get_visual_tables)
```

For endpoint-level timing (including middleware and serialization), use `httpx`/`TestClient` or `curl -w '%{time_total}'` against a running server.

---

## Appendix B: Quick checklist

- [x] P0-1 licence caching and throttled watermark writes
- [x] P0-2 `/tables/visual` read-only, bulk-loaded, summary endpoint
- [x] P0-3 dashboard aggregation and removal of request-path writes
- [x] P0-4 single settings provider and backend settings cache
- [x] P1-1 indexes, SQLite WAL/busy timeout, explicit fallback
- [x] P1-2 gzip middleware
- [x] P1-3 self-hosted font, dynamic imports, page splitting, request caching, visibility-aware polling
- [x] P1-4 startup/packaging cleanup (`--onedir`, migrations only when needed, `npm ci`)
- [x] P2-1 repository hygiene
- [x] P2-2 dependency pinning and driver cleanup
- [ ] Add query-count/latency regression tests
- [ ] Re-run baseline on the real deployment target
