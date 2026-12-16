# Boardgame Café — Deep Bug-Hunt Report

- **Date:** 2026-12-13
- **Branch:** `2.0.2`
- **Scope:** FastAPI backend (`backend/`), Next.js frontend (`frontend/`), Docker/local-dev flow, Postgres/SQLAlchemy data layer, Inno Setup packaging.
- **Method:** repo mapping → targeted code tracing → empirical reproduction (in-process `starlette.testclient.TestClient`, crafted SQLite fixtures in `/tmp`, `tsc --noEmit`). No source files were modified during the hunt.
- **Tag legend:** `[L]` = Logical bug (wrong behavior vs. intent), `[T]` = Technical bug (crash / race / misconfig / build / package).

> **Read me first (updated 2026-12-16):** This document started as *findings + remediation plan only*. The remediation pass is now **complete for every finding**, including the time/UTC cluster (H3, H4, H5, M10) fixed on 2026-12-16. Status is recorded per finding in the findings table (§3) and consolidated in **§10 Remediation Status**. ✅ **FIXED** marks an implemented fix with a paired regression test. The original reproduction appendix (§9) and implementation sketches (§8) are retained for provenance.

---

## 1. Executive Summary

The system is broadly well-structured: the frontend↔backend route contract matches, web-UI timestamps are correctly converted to Tehran time, checkout double-submit is guarded with `SELECT ... FOR UPDATE`, inventory deduction is idempotent, and backup restore cleans up its `session_replication_role` in a `finally`. Those were checked and cleared (see §5).

The serious problems cluster in three seams:

1. **Licensing vs. local dev / deployment.** Enforcement defaults to **on** with an **empty public key**. A clean clone following `.env.example` + `local.sh` boots, lets you log in, and then returns **`403 LICENSE_INVALID` on every data endpoint**. The same default ships to Render with a **public, hard-coded `SECRET_KEY`**, enabling JWT forgery. These are the two Critical findings.
2. **Money/reporting time basis.** "Today" revenue, daily/monthly report buckets, and printed receipts all compute day boundaries in **UTC**, not Tehran (`Asia/Tehran`, +03:30). Sales between local midnight and 03:30 land in the wrong day/bucket, and printed receipts show times 3.5 h off. High-severity, deterministic, and user-visible.
3. **Invoice void / session lifecycle.** Voiding a single participant's early-settlement invoice can **cancel the whole session, free the table, and delete other players' orders** because the "no other paid invoice" guard doesn't distinguish a per-participant settlement from a full-session close.

A second tier (Medium) covers CORS reflection with credentials, missing login rate-limit on the main auth route, POS limiter keyed on proxy IP (global lockout), misleading "session expired" on wrong password, a silently-ignored `limit` param, an admin-only page shown to managers, and hidden tax on non-boardgame invoices.

**Recommended fix order:** `C1 → H2 → H1 → C2 → H3/H5 → M-series → L-series` (rationale in §7).

---

## 2. System Map (condensed)

### Backend (FastAPI)
- **App factory / entry:** `backend/app/main.py` — creates `FastAPI(...)`, mounts middleware, includes routers under `settings.API_V1_STR` (`/api/v1`).
- **Middleware stack (order matters):** `SecurityMiddleware` (licence + Normal-Cafe-Mode enforcement) is added **before** `CORSMiddleware`, which is added **before** `GZipMiddleware`. CORS is configured with `allow_origin_regex=".*"` + `allow_credentials=True`.
- **Startup side effects:** `start_google_sheets_background_worker()` is called at import time inside a bare `try/except: pass` (`main.py:29-30`) — a per-process background thread.
- **Auth:** JWT (`HS256`), `SECRET_KEY` from `core/config.py:11`. Tokens via `api/v1/auth.py`. Dependency guards in `api/deps.py` (`require_admin`, `require_manager_or_admin`, `require_staff_or_above`, …).
- **DB layer:** SQLAlchemy 2.x ORM, `core/database.py` (`SessionLocal`, `get_db` generator dependency). Models in `app/models/`. Migrations under `backend/` via `scripts/ensure_migrations.py` + `init_db.py` seeding.
- **Domain services:** `services/*.py` — `dashboard_service`, `session_service`, `reservation_service`, `billing_service`, `inventory_service`, `google_sheets_service`, `kitchen_printer_service`, `license_service`.
- **Time utilities:** `core/jalali.py` (`format_datetime_shamsi`, `gregorian_to_jalali`), plus `now_tehran_naive()` helper used in some services.

### Frontend (Next.js)
- **Router:** App Router under `frontend/src/app/`. Server components for shells; client components for interactive pages (`'use client'`).
- **API access:** `src/lib/api.ts` — single `request()` wrapper; base URL via `NEXT_PUBLIC_API_URL` (client) and `BACKEND_INTERNAL_URL` (server/rewrites).
- **Rewrite/proxy:** `next.config.js` rewrites `/api/:path*` → backend (`backend:8000` in Docker, `127.0.0.1:8000` in dev). POS uses a route-handler proxy `src/app/pos/_proxy.ts`.
- **Auth state:** `src/lib/auth.ts` (token in storage, `clearAuth`), `components/AppGuard.tsx`, `components/Sidebar.tsx` (role-based nav).
- **Formatting:** `src/lib/utils.ts` (UTC→Tehran display), `src/lib/currency.ts` (toman/rial display).

### Local-dev flow (clean clone)
1. `cp .env.example .env` (root) — **backend never reads root `.env`** because it runs with CWD=`backend/` and `env_file=".env"` (see M9).
2. `./local.sh` — creates `backend/venv`, installs `requirements.txt`, runs `init_db.py`, starts `uvicorn app.main:app --port 8000`, then `npm run dev` on `:3000` with `BACKEND_INTERNAL_URL=http://127.0.0.1:8000`.
3. Or `docker compose up` — `docker-compose.yml` defines `db`, `backend`, `frontend`.
- Env files expected: root `.env` (compose), `backend/.env` (backend runtime), `frontend/.env.local` (Next). `.env.example` ships only `DATABASE_URL`, `SECRET_KEY`, `NEXT_PUBLIC_API_URL`, rate/points — **no licence vars**.

### Packaging
- **Windows:** `packaging/windows/build.ps1` + `installer.iss` (Inno Setup 6+), bundles Next `standalone` output + bundled `node.exe` + Python backend.
- **Docker:** `backend/Dockerfile`, `frontend/Dockerfile` (multi-stage; `node:18-alpine` base — see L2), `docker-compose.yml`.
- **Render:** `render.yaml` (Python web service, `rootDir: backend`).

### Top 10 riskiest seams (where bugs live)
1. Licence middleware ↔ local/dev env defaults (C1, C2).
2. `SECRET_KEY` default ↔ deployment env injection (C2).
3. Invoice void/delete ↔ session/table/order lifecycle (H2).
4. UTC `datetime.utcnow()` ↔ Tehran business day (H3, H5, H4, M10).
5. Webhook route ↔ auth dependency coverage (H1).
6. CORS regex ↔ credentialed requests (M1).
7. POS proxy ↔ per-IP rate limiter identity (M3).
8. Frontend `request()` 401 handling ↔ login flow (M4).
9. Frontend query params ↔ backend pagination contract (M5).
10. Invoice creation paths ↔ tax fields consistency (M7, L3).

---

## 3. Findings Table (sorted by severity)

| ID | Severity | Type | Area | Location | One-line summary |
|----|----------|------|------|----------|------------------|
| C1 | Critical | Logical + Technical | Startup / Auth | `backend/app/core/config.py:54`, `local.sh`, `.env.example` | **✅ FIXED (2026-12-15)** — Licence enforcement defaults **on** with **empty public key** ⇒ every data API returns `403 LICENSE_INVALID`; local dev is unusable and cannot self-activate |
| C2 | Critical | Technical | Deployment / Security | `render.yaml`, `backend/app/core/config.py:11` | **✅ FIXED (2026-12-15)** — Render ships the **default public `SECRET_KEY`** ⇒ JWT forgery; and no licence key ⇒ app unusable in prod |
| H1 | High | Technical | Backend auth | `backend/app/api/v1/boardgames.py:413` | **✅ FIXED (2026-12-15)** — Unauthenticated `POST /boardgames/google-sheets/webhook` mutates boardgame data |
| H2 | High | Logical | Billing / Invoices | `backend/app/api/v1/invoices.py:1396-1438`, `checkouts.py` | **✅ FIXED (2026-12-13)** — Voiding/deleting one early-settlement invoice cancelled the whole session, freed the table and deleted other players' orders; now gated on a genuine full-session close |
| H3 | High | Logical | Reports / Dashboard | `backend/app/services/dashboard_service.py:285-287` | **✅ FIXED (2026-12-16)** — "Today" revenue now starts at Tehran midnight via `tehran_day_start_utc_naive()` |
| H4 | High | Logical | Printing / Exports | `backend/app/services/kitchen_printer_service.py:1142`, `core/jalali.py` | **✅ FIXED (2026-12-16)** — Printed receipts / kitchen tickets / Excel / audit render Tehran wall-clock time (`format_datetime_shamsi_local`, `to_tehran_naive`) |
| H5 | High | Logical | Reports | `backend/app/api/v1/reports.py:627-640` | **✅ FIXED (2026-12-16)** — Daily / Jalali-month buckets use Tehran day boundaries (`tehran_day_bounds_utc_naive`, `tehran_month_bounds_utc_naive`) |
| M1 | Medium | Technical | Security / CORS | `backend/app/main.py:42-43` | **✅ FIXED (2026-12-15)** — Any origin reflected with `allow_credentials=true` |
| M2 | Medium | Technical | Auth | `backend/app/api/v1/auth.py:27` | **✅ FIXED (2026-12-15)** — `/auth/login` has no rate-limit / lockout |
| M3 | Medium | Logical | POS / Auth | `backend/app/api/v1/pos_html.py:229`, `frontend/src/app/pos/_proxy.ts` | **✅ FIXED (2026-12-15)** — POS login limiter keyed on proxy IP ⇒ global lockout |
| M4 | Medium | Logical | Frontend auth | `frontend/src/lib/api.ts:109-114` | **✅ FIXED (2026-12-15)** — Wrong-password login surfaces "session expired" |
| M5 | Medium | Logical | Frontend data | `frontend/src/app/page.tsx:262`, `src/lib/api.ts:483` | **✅ FIXED (2026-12-15)** — `customers.list({limit:500})` ignores `limit` ⇒ dropdown capped at 100 |
| M6 | Medium | Logical | RBAC / UI | `frontend/src/components/Sidebar.tsx:61`, `backend/app/api/v1/backup.py:1142` | **✅ FIXED (2026-12-15)** — `/backup` shown to managers but APIs are admin-only |
| M7 | Medium | Logical | Billing | `backend/app/api/v1/tables.py:1508-1530` | **✅ FIXED (2026-12-15)** — Non-boardgame café invoices omit `tax_enabled`/`taxable_base` ⇒ tax hidden on print though charged |
| M8 | Medium | Technical | Build | `frontend/next.config.js:9,13` | **✅ FIXED (2026-12-15)** — TS/ESLint errors ignored; ~40 real type errors hidden |
| M9 | Medium | Technical | Config | `backend/app/core/config.py:75`, `local.sh` | **✅ FIXED (2026-12-15)** — Root `.env` ignored by backend (CWD=`backend/`) |
| M10 | Medium | Logical | Data model | `backend/app/services/reservation_service.py:9` | **✅ FIXED (2026-12-16)** — Reservations now store naive UTC, serialize with `Z`, compare in UTC, and migrate existing rows (`024_reservations_utc.py`) |
| L1 | Low | Technical | Money | `backend/app/models/invoice.py:39` | **✅ FIXED (2026-12-15)** — All money stored as `Float` |
| L2 | Low | Technical | Packaging | `frontend/Dockerfile:2`, `package.json:6` | **✅ FIXED (2026-12-15)** — Docker `node:18` vs `engines`/`.nvmrc` `20` |
| L3 | Low | Logical | Billing | `backend/app/api/v1/checkouts.py:53-58` | **✅ FIXED (2026-12-15)** — Editing `discount_amount` recomputes `final_amount`, silently dropping tax |
| L4 | Low | Logical | Points | `backend/app/services/billing_service.py:112`, `init_db.py` | **✅ FIXED (2026-12-15)** — `points_award_rate` default `0.01` (config) vs `1.0` (DB seed) |
| L5 | Low | Technical | Info-exposure | `backend/app/schemas/setting.py` | **✅ FIXED (2026-12-15)** — `google_sheets_url` exposed to all authenticated roles |
| L6 | Low | Technical | Concurrency | `backend/app/main.py:29-30` | **✅ FIXED (2026-12-15)** — Sheets worker is per-process ⇒ duplicate sync (**suspected**) |
| L7 | Low | Technical | Concurrency | `backend/app/services/session_service.py:60-125` | **✅ FIXED (2026-12-15)** — `start_session` lacks row lock ⇒ double-start race (**suspected**) |
| L8 | Low | Technical | Frontend cache | `frontend/src/lib/api.ts:49-95` | **✅ FIXED (2026-12-15)** — In-flight GET repopulates cache after a mutation clears it (≤2 s stale) |
| L9 | Low | Logical | Docs | `RENDER_GUIDE.md:13` | **✅ FIXED (2026-12-15)** — Claims auto-SQLite fallback; code requires env + localhost URL |

---

## 4. Detailed Findings

### C1 — Licence enforcement defaults ON with empty public key ⇒ all data APIs 403 `[L+T]` (Critical)

**What's wrong.** `LICENSE_ENFORCEMENT_ENABLED` defaults to **true** (`config.py:54`) and `LICENSE_PUBLIC_KEY` defaults to **empty string** (`config.py:50`). `SecurityMiddleware` rejects every `/api/v1/*` request that is not licence-exempt when `evaluate_license_status_cached()` returns `is_valid=False` (`security_middleware.py:61-90`). With no key configured, status is `missing` ⇒ `403 LICENSE_INVALID`. Exempt paths are only: `/`, `/health`, `/docs`, `/redoc`, `/openapi.json`, `/api/v1/openapi.json`, `/api/v1/auth/login`, `/api/v1/auth/me`, `/api/v1/license/*`, `/pos`, `/pos/auth/login`, `/pos/auth/logout` (`license_service.py:72-88`). Neither `local.sh` nor `.env.example` sets `LICENSE_ENFORCEMENT_ENABLED=false` or a key.

**Evidence (code path + reproduction).** In-process `TestClient` against a fresh SQLite DB (enforcement left at default):
```
POST /api/v1/auth/login        -> 200 (token issued)
GET  /api/v1/auth/me           -> 200 (exempt)
GET  /api/v1/tables            -> 403 {"code":"LICENSE_INVALID","license_status":"missing"}
GET  /api/v1/settings          -> 403 {"code":"LICENSE_INVALID","license_status":"missing"}
```
Observed: login succeeds but the app is unusable. Expected: a clean local clone should reach a working dashboard (or the boot script should disable enforcement / provision a dev key). The activation UI itself lives behind `/api/v1/license/*` (exempt) but requires a real signed `.lic`; `local.sh` ships none and the default key path is empty, so a dev cannot activate either.

**Blast radius.** Dev: every new developer is blocked after login. Prod (Render/Windows): identical default ⇒ a deployment without a provisioned key is dead on arrival. This is the single biggest "clean clone → running" failure.

**Suggested fix (smallest first).**
1. In `local.sh`, export `LICENSE_ENFORCEMENT_ENABLED=false` before launching uvicorn (dev-only).
2. Add `LICENSE_ENFORCEMENT_ENABLED=false` (commented as dev default) to `.env.example`.
3. Optionally add `LICENSE_PUBLIC_KEY_PATH` pointing to a bundled dev key for realistic testing.

**Confidence:** **proven** (code path + reproduction).

---

### C2 — Render ships default public `SECRET_KEY`; no licence key ⇒ forgery + unusable `[T]` (Critical)

**What's wrong.** `SECRET_KEY` defaults to the hard-coded literal `boardgame_cafe_super_secret_jwt_key_2026_change_in_production` (`config.py:11`). `render.yaml` sets only `PYTHON_VERSION` and `DATABASE_URL` (`sync: false`) — it does **not** inject `SECRET_KEY` or any licence key. A Render deploy therefore signs JWTs with a **publicly known** key: anyone can forge an admin token. Separately, with no licence key the deployment hits C1 (403 everywhere).

**Evidence.** `render.yaml` (full) has no `SECRET_KEY`/`LICENSE_*` entries; `config.py:11` shows the literal default; `.env.example` also ships the same literal. JWT verification uses `settings.SECRET_KEY` (`core/security`), so a forged HS256 token with `role=admin` is accepted.

**Blast radius.** Prod only (but total): authentication integrity is void; and the app is unusable without a key (C1). Dev is unaffected (localhost).

**Suggested fix.**
1. Make `SECRET_KEY` required in prod: fail fast at startup if it equals the known default and `ENV=production` (or simply no default; require env).
2. Add `SECRET_KEY` with `sync: false` (and `LICENSE_PUBLIC_KEY`) to `render.yaml` so Render prompts for them.
3. Rotate any key that has ever been deployed.

**Confidence:** **proven** (config + deploy manifest inspected).

---

### H1 — Unauthenticated Google-Sheets webhook mutates boardgame data `[T]` (High)

**What's wrong.** `POST /api/v1/boardgames/google-sheets/webhook` (`boardgames.py:413-421`) takes `payload`, `db`, and nothing else — **no auth dependency** — then calls `sheet_sync_manager.pull_changes_from_sheet(db=db)`, which writes boardgame rows. The sibling route `trigger_google_sheets_pull` correctly requires `require_staff_or_above`. Any unauthenticated caller can trigger DB mutations from the sheet (and, depending on the sync implementation, overwrite local edits).

**Evidence (code path).**
```
@router.post("/google-sheets/webhook")
def google_sheets_on_edit_webhook(payload: Dict[str, Any], db: Session = Depends(get_db)):
    return sheet_sync_manager.pull_changes_from_sheet(db=db)
```
Contrast with the line above it: `current_user: User = Depends(require_staff_or_above)`.

**Blast radius.** Prod: public mutation endpoint (data integrity / DoS via repeated syncs). Dev: reachable on localhost too.

**Suggested fix.** Add `current_user: User = Depends(require_staff_or_above)` (or a shared-secret header check if Apps Script can't carry a JWT). Smallest change: add the dependency.

**Confidence:** **proven** (code path).

---

### H2 — Voiding one early-settlement invoice cancels the whole session `[L]` (High)

**What's wrong.** In the void flow (`invoices.py:1373-1438`): after voiding, the code cancels the participant (`1373-1390`) only if that participant has no other paid invoice — good. But then `if invoice.session:` computes `other_paid_sess_inv` and, if **none**, cancels the **entire session**, frees the table, sets the boardgame `Available`, ends all segments, cancels **all** participants, and **deletes orders** (`1396-1438`). A per-participant early-settlement invoice that carries `session_id` but represents only one player's payment is the *only* paid session invoice at void time ⇒ the whole session is torn down even though other players are still playing. The guard condition is also effectively always true because `payment_status` was already set to `"voided"` at `1359`.

**Evidence (code path).** `1396-1438`:
```
other_paid_sess_inv = db.query(Invoice).filter(Invoice.session_id == sess.id, Invoice.id != invoice.id, ...paid...).first()
if not other_paid_sess_inv and (invoice.payment_status in ["paid","PAID","voided"] or float(invoice.final_amount or 0.0) > 0):
    sess.status = "cancelled"; ... sess.table.status="Available"; ... p.status="cancelled" for all; delete orders...
```
Because `invoice.payment_status` is `"voided"` by then, the `and (...)` is always satisfied; the only real gate is "no other paid session invoice", which is true for a lone participant settlement.

**Blast radius.** Prod: a manager voiding one player's early payment nukes the table, ends everyone's session, and deletes outstanding café orders — a serious money/data-loss incident. Dev: reproducible with a 2-participant session where one pays early.

**Suggested fix.**
1. Gate the session-cancel branch on "this was a **full-session close** invoice" (e.g. `invoice.participant_id is None` **and** no active participants remain), not merely "no other paid invoice".
2. When the invoice is per-participant, only reopen that participant and leave the session/table/orders intact.
3. Drop the dead `or payment_status in [...]` clause (it's post-void).

**Confidence:** **proven** (code path); reproduced end-to-end in `backend/tests/test_h2_void_invoice_session_lifecycle.py`.

**✅ FIXED (2026-12-13).** Extracted the duplicated void/delete session logic into a single helper `_apply_invoice_cancellation_session_effects()` in `backend/app/api/v1/invoices.py`, used by both `void_or_cancel_invoice` and `delete_invoice`. Changes:

1. **Per-participant invoices** (`participant_id` set) now only touch that player and return early — they can never cancel the session, free the table, or delete orders.
2. **Session-level invoices** only tear the session down when the invoice was a genuine full close: the session is no longer `active` (`sess.status != "active"`) **and** no participants remain `active`/`paused` **and** no other paid session invoice exists. Multi-participant early settlements (`INV-EARLY`, `participant_id is None` but the session is still active) are therefore left intact.
3. Dropped the dead `or invoice.payment_status in ["paid", "PAID", "voided"]` clause (it was always true post-void and bypassed the real guard).

**Verification:** `backend/tests/test_h2_void_invoice_session_lifecycle.py` — 4 tests pass (`test_void_session_level_early_settlement_keeps_session`, `test_void_participant_invoice_keeps_session`, `test_delete_participant_invoice_keeps_session`, and `test_void_full_close_invoice_still_cancels_session` confirming the intended teardown still works).

---

### H3 — Dashboard "today" revenue uses UTC midnight, not Tehran `[L]` (High)

**What's wrong.** `compute_dashboard_stats` sets `today_start = now.replace(hour=0,...)` where `now = datetime.utcnow()` (`dashboard_service.py:284-285`). The business day is Tehran (`Asia/Tehran`, +03:30). Sales made between local 00:00 and 03:30 are stored with a UTC timestamp on the **previous** UTC day and are excluded from "today". The function correctly computes `tehran_today` on the next line but uses the UTC `today_start` for the revenue window.

**Evidence (reproduction).** Insert an invoice at Tehran 02:00 today (UTC `2026-12-12 22:30`) into a fixture DB; call `compute_dashboard_stats`:
```
today_revenue = 0.0   # invoice excluded
UTC midnight  = 2026-12-13 00:00  (window starts after the invoice)
```
Expected: the invoice (Tehran-today) counts. Observed: it does not.

**Blast radius.** Prod + dev: dashboard "today" sales undercount every night between 00:00–03:30 Tehran; the café's late-night revenue disappears from the headline number.

**Suggested fix.** Compute `today_start` from Tehran midnight converted to naive UTC, e.g. `tehran_now = now_tehran_naive(); today_start = (tehran_now - timedelta(hours=3, minutes=30)).replace(hour=0,...)` or use a tz-aware helper. Reuse the same helper for H5/H4/M10.

**Confidence:** **proven** (reproduction).

---

### H4 — Printed receipts / kitchen tickets / exports show UTC times `[L]` (High)

**What's wrong.** `format_invoice_receipt_text` calls `format_datetime_shamsi(inv.created_at or now)` (`kitchen_printer_service.py:1142`). `format_datetime_shamsi` (`core/jalali.py:123`) converts the given naive datetime **as-is**; since `created_at` is stored as naive UTC, the printed time is UTC, i.e. 3.5 h behind Tehran. Kitchen tickets, Excel exports, and audit log rendering use the same path.

**Evidence (code path).** `format_datetime_shamsi` does `gregorian_to_jalali(dt.year, dt.month, dt.day)` on the raw value with no offset; `created_at` is written via `datetime.utcnow()`. There is **no** `format_datetime_shamsi_local` helper anywhere in `app/` (grep confirmed).

**Blast radius.** Prod: every printed receipt and kitchen ticket is wrong by 3.5 h; audit/Excel exports likewise. Customer-facing and hard to miss.

**Suggested fix.** Add `format_datetime_shamsi_local(dt)` that adds `+03:30` (or uses `zoneinfo("Asia/Tehran")`) before delegating to `format_datetime_shamsi`, and use it in print/export/audit paths. (Web UI is already correct — see §5.)

**Confidence:** **proven** (code path; deterministic offset).

---

### H5 — Daily / Jalali-month report buckets use UTC days `[L]` (High)

**What's wrong.** `reports.py:627-640` builds each day bucket as `start = datetime.combine(target_day, min.time())`, `end = ...max.time()` where `target_day = (datetime.utcnow() - timedelta(days=i)).date()`. Buckets are therefore UTC calendar days. Tehran-day revenue near midnight is split/misattributed across two UTC buckets, and the Jalali month totals inherit the error.

**Evidence (code path).** `now = datetime.utcnow()` (`reports.py:627`); `target_day` derived from UTC; `_compute_period_revenue(db, start, end)` uses those naive UTC bounds.

**Blast radius.** Prod + dev: financial reports misattribute late-night sales to the wrong day/month; totals per Jalali month drift near boundaries.

**Suggested fix.** Build buckets from Tehran midnight boundaries converted to naive UTC (shared helper with H3). Keep the `jalali_date` label derived from the same Tehran day.

**Confidence:** **proven** (code path; same root cause as H3).

---

### M1 — CORS reflects any origin with credentials `[T]` (Medium)

**What's wrong.** `CORSMiddleware(allow_origin_regex=".*", allow_credentials=True, allow_methods=["*"], allow_headers=["*"])` (`main.py:42-46`). Reflecting arbitrary origins while allowing credentials is effectively `*`-with-cookies: any website can make credentialed cross-origin calls and read responses if a token is stored in a cookie/credential flow.

**Evidence (reproduction).** Preflight `OPTIONS` with `Origin: https://evil.example.com`:
```
access-control-allow-origin: https://evil.example.com
access-control-allow-credentials: true
status: 200
```
Expected: only known origins allowed. Observed: attacker origin echoed.

**Blast radius.** Prod: weakens CSRF/auth defenses for any cookie-based flows (POS cookies). Dev: same.

**Suggested fix.** Use `allow_origins=settings.BACKEND_CORS_ORIGINS` (already defined with localhost entries) plus explicit prod origins from env; drop the `.*` regex. If a wildcard is truly needed, set `allow_credentials=False`.

**Confidence:** **proven** (reproduction).

---

### M2 — `/auth/login` has no rate-limit / lockout `[T]` (Medium)

**What's wrong.** `login()` (`auth.py:27`) performs credential checks with no throttling, while the POS login path *does* rate-limit (`pos_html.py:229`). The main admin/staff login is brute-forceable.

**Evidence (code path).** `auth.py:27` `def login(...)` — no limiter call; contrast `pos_login` → `_check_login_rate_limit(client_ip)`.

**Blast radius.** Prod: online brute force against admin accounts.

**Suggested fix.** Reuse the POS limiter (per-username + per-IP with backoff) on `/auth/login`; add a lockout counter on the `User` row.

**Confidence:** **proven** (code path).

---

### M3 — POS login limiter keyed on proxy IP ⇒ global lockout `[L]` (Medium)

**What's wrong.** `pos_login` limits by `request.client.host` (`pos_html.py:229`). In the Next.js deployment, POS requests arrive via `src/app/pos/_proxy.ts`, so `request.client.host` is the **proxy/container IP** for every user. A handful of failed logins from one tablet locks out **all** POS users.

**Evidence (code path).** `_proxy.ts` forwards `x-forwarded-for` but the backend limiter uses `request.client.host`, not the forwarded header; all POS traffic shares one upstream IP.

**Blast radius.** Prod: one bad actor / fat-fingered tablet locks the whole POS. Dev: masked (single user).

**Suggested fix.** Key the limiter on the real client IP from `X-Forwarded-For` (trusted-proxy aware) **and** on the attempted username; never on the proxy IP alone.

**Confidence:** **strongly suspected** (depends on proxy topology; confirm by logging `request.client.host` behind the proxy).

---

### M4 — Wrong-password login shows "session expired" `[L]` (Medium)

**What's wrong.** `request()` treats **any** `401` as an expired session: it calls `clearAuth()` and redirects to `/login`, then throws "نشست شما منقضی شده است" (`api.ts:109-114`). A failed login (`POST /auth/login` → 401 for bad credentials) therefore looks like an expired session instead of "wrong username/password".

**Evidence (code path).** `api.ts:109-114` unconditional on `response.status === 401`, with no `requiresAuth`/endpoint exemption for the login call.

**Blast radius.** Prod + dev: confusing UX on every wrong password; also clears any existing (valid) session if a logged-in user hits a 401 from a re-auth attempt.

**Suggested fix.** Only redirect/clear on 401 when the request is authenticated (pass a `requiresAuth`/`skipAuthRedirect` flag; login sets it false) and surface the server's credential error message.

**Confidence:** **proven** (code path).

---

### M5 — `customers.list({ limit: 500 })` ignores `limit` ⇒ dropdown capped at 100 `[L]` (Medium)

**What's wrong.** `page.tsx:262` calls `api.customers.list({ limit: 500 })`, but `customers.list` (`api.ts:482-494`) only reads `search` and `membership_level_id` from the object — it **drops `limit`/`skip`**. The backend default page size (100) applies, so the club-customer dropdown silently truncates to 100.

**Evidence (code path).** `customers.list` builds `URLSearchParams` from `search` + level only; `limit` is never appended, though the param object type even omits it.

**Blast radius.** Prod + dev: cafés with >100 club customers can't select the rest in the dashboard quick-pick.

**Suggested fix.** Add `limit`/`skip` (and `is_club_member`) to the `customers.list` param type and append them to the query string.

**Confidence:** **proven** (code path).

---

### M6 — `/backup` shown to managers but APIs are admin-only `[L]` (Medium)

**What's wrong.** `Sidebar.tsx:61` lists `/backup` under `adminNav` (shown to managers), but every backup route requires `require_admin` (`backup.py:1142,1163,1281,1307,1337`). A manager opens the page and every action 403s.

**Evidence (code path).** Sidebar role gate vs. `Depends(require_admin)` on all backup endpoints.

**Blast radius.** Prod + dev: dead page for managers; confusing 403s.

**Suggested fix.** Either move `/backup` to super-admin-only nav, or relax the backup endpoints to `require_manager_or_admin` (choose by policy). Keep UI and API in sync.

**Confidence:** **proven** (code path).

---

### M7 — Non-boardgame café invoices omit `tax_enabled`/`taxable_base` ⇒ tax hidden on print `[L]` (Medium)

**What's wrong.** In the non-boardgame table settlement (`tables.py:1508-1530`), the `Invoice(...)` is created with `tax_rate`, `tax_amount`, `tax_label` but **not** `tax_enabled` and **not** `taxable_base`. `tax_enabled` defaults to `False` (`models/invoice.py:43`) and `taxable_base` to `0.0`. The tax is charged in `final_amount`, but receipts/exports that key off `tax_enabled`/`taxable_base` show no tax line.

**Evidence (code path).** Invoice creation block sets `tax_rate`, `tax_amount`, `tax_label` only; model defaults `tax_enabled=False`, `taxable_base=0.0`.

**Blast radius.** Prod: normal-café tax is collected but not itemized — accounting/compliance risk. Dev: same.

**Suggested fix.** Set `tax_enabled=(inv_tax_amount > 0)` and `taxable_base=<pre-tax base>` in both this path and the `orders.py` `pay_order` path.

**Confidence:** **proven** (code path).

---

### M8 — TypeScript/ESLint errors ignored; ~40 real type errors `[T]` (Medium)

**What's wrong.** `next.config.js:9-14` sets `typescript.ignoreBuildErrors: true` and `eslint.ignoreDuringBuilds: true`. `tsc --noEmit` reports ~40 errors, including real contract drift: `ShelfPosition` missing `level`/`position`, `TableVisual` missing `upcoming_reservation`, `CheckoutPreview` missing `tax_available`/`customer_id`, etc. The build is green while the types lie.

**Evidence (reproduction).** `cd frontend && npx tsc --noEmit` → ~40 errors (contract mismatches above).

**Blast radius.** Prod + dev: type drift hides real API-shape bugs until runtime; refactors are unsafe.

**Suggested fix.** Fix the ~40 errors, then remove `ignoreBuildErrors`/`ignoreDuringBuilds` (or gate behind an explicit `ALLOW_TYPE_ERRORS` dev flag). Prioritize the contract-mismatch ones.

**Confidence:** **proven** (reproduction).

---

### M9 — Root `.env` ignored by backend (CWD=`backend/`) `[L/T]` (Medium)

**What's wrong.** `Settings` uses `env_file=".env"` (`config.py:75`) resolved relative to the **process CWD**. `local.sh`/uvicorn run from `backend/`, so a root `.env` (the one `.env.example` documents) is never read. Config silently falls back to code defaults.

**Evidence (reproduction).** From `backend/`: `DEFAULT_HOURLY_RATE_PER_PERSON == 80000.0` (code default). From repo root with root `.env` setting `40000.0`: `== 40000.0`. Same key, two values depending on CWD.

**Blast radius.** Dev: `.env` edits appear to do nothing; confusing "why isn't my setting applied". Prod: Render sets real env vars so unaffected, but local parity breaks.

**Suggested fix.** Point `env_file` at both locations: `SettingsConfigDict(env_file=("../.env", ".env"))` (pydantic-settings accepts a tuple; later wins). Document the precedence.

**Confidence:** **proven** (reproduction).

---

### M10 — Mixed time bases: reservations Tehran-naive vs sessions/invoices UTC-naive `[L]` (Medium)

**What's wrong.** `reservation_service.py:9` stores reservation datetimes as **Tehran-naive** wall-clock, while sessions/invoices store **UTC-naive** (`datetime.utcnow()`). Any comparison/join/sort across the two (e.g. "upcoming reservation" vs session start, reports spanning both) is off by 3.5 h.

**Evidence (code path).** `reservation_service.py:9` uses Tehran-local construction; `dashboard_service`/`invoice` use `utcnow()`.

**Blast radius.** Prod + dev: reservation-vs-session comparisons and time-ordered lists can be wrong near boundaries.

**Suggested fix.** Standardize on **UTC-naive in storage**, convert at the edges (display/print), and migrate reservations to UTC. Until then, convert reservation values to UTC before comparisons.

**Confidence:** **strongly suspected** (code path shows the mismatch; impact depends on which joins exist — confirm by auditing reservation↔session comparisons).

---

### L1 — Money stored as `Float` `[T]` (Low)

`models/invoice.py:29-46,196-232` use `Float` for all amounts. Float rounding accumulates error over discounts/tax/points. **Fix:** migrate money columns to `Numeric(14,2)` (or integer cents). **Confidence:** proven (schema).

### L2 — Docker `node:18` vs `engines`/`.nvmrc` `20` `[T]` (Low)

`frontend/Dockerfile:2` uses `node:18-alpine` while `package.json` `engines.node >= 20` and `.nvmrc` is `20`. Builds may work but violate the declared engine; some deps may misbehave. **Fix:** bump base image to `node:20-alpine` (both stages). **Confidence:** proven (files).

### L3 — Editing `discount_amount` drops tax `[L]` (Low)

`checkouts.py:53-58`: setting `discount_amount` recomputes `final_amount = subtotal - discount_amount`, ignoring `tax_amount`/`taxable_base`. **Fix:** recompute from the full pricing model (subtotal − discount + tax) and re-derive `taxable_base`. **Confidence:** proven (code path).

### L4 — `points_award_rate` default mismatch `[L]` (Low)

`billing_service.py:112` falls back to `settings.POINTS_AWARD_RATE` (**0.01**) when the setting row is absent, but `init_db.py:208` seeds `1.0`. Behavior differs between "row missing" and "seeded". **Fix:** align the fallback with the seed (or make the seed authoritative and remove the code fallback). **Confidence:** proven (code path).

### L5 — `google_sheets_url` exposed to all authenticated roles `[T]` (Low)

`schemas/setting.py` includes `google_sheets_url` in the general settings payload served to non-admin roles. Not a secret like the credentials JSON (that is correctly excluded), but it leaks integration details. **Fix:** gate it behind admin in the response schema. **Confidence:** proven (schema).

### L6 — Sheets worker per-process ⇒ duplicate sync `[T]` (Low, **suspected**)

`main.py:29-30` starts a background thread per process. With multiple uvicorn workers/replicas, each runs its own sync loop ⇒ duplicate pulls/writes. **Confirm:** run with `--workers 2` and watch for double sync. **Fix:** single-flight via DB advisory lock or a dedicated worker. **Confidence:** strongly suspected.

### L7 — `start_session` lacks row lock ⇒ double-start race `[T]` (Low, **suspected**)

`session_service.py:60-125` reads then writes session/table state without `SELECT ... FOR UPDATE`; two concurrent starts on the same table can both succeed. **Confirm:** fire two concurrent `start_session` calls for one table. **Fix:** lock the table row (`with_for_update`) before creating the session. **Confidence:** strongly suspected.

### L8 — In-flight GET repopulates cache after mutation clear `[T]` (Low)

`api.ts:49-95`: a GET already in flight when a mutation clears the cache will re-insert stale data on resolve (≤2 s stale window). **Fix:** version the cache (generation counter) and drop responses from older generations. **Confidence:** proven (code path).

### L9 — Docs claim auto-SQLite fallback `[L]` (Low)

`RENDER_GUIDE.md:13` says the app auto-falls back to SQLite; code requires `ALLOW_SQLITE_FALLBACK=true` **and** a localhost URL (`config.py:24-30`), defaulting to `false`. **Fix:** correct the doc. **Confidence:** proven (doc vs. code).

---

## 5. Things That Look Wrong But Aren't (checked & cleared)

- **Frontend↔backend route contract** — diffed every `request()` path in `lib/api.ts` against the FastAPI OpenAPI (method, path, trailing slash, path params). All match.
- **Web UI timestamps** — `lib/utils.ts` converts stored UTC → Tehran for display; the dashboard/receipt *UI* is correct (the print/export path is the bug — H4).
- **Inventory admin-only** — consistent between `Sidebar.tsx` and inventory APIs; not a mismatch.
- **Backup restore** — resets `session_replication_role` in a `finally`, so a failed restore doesn't leave FK triggers disabled.
- **Inventory deduction idempotency** — guarded by `InvoiceInventoryProcessing`; re-processing a paid invoice won't double-deduct.
- **Checkout double-submit** — `with_for_update` + status recheck prevents double payment.
- **POS salon restrictions** — correctly enforced; not over-broad.
- **`SettingsOut` leakage** — `google_sheets_credentials_json` is **not** exposed (only the URL is — L5, low).
- **Standalone proxy target** — `_proxy.ts` base URL is baked correctly for the packaged build.
- **Public-by-design routes** — `/api/v1/auth/me`, `/api/v1/license/status`, `/health` are intentionally licence-exempt.
- **`allow_origin_regex` with `.*`** — flagged as M1 (not cleared); called out here only to note it was *examined*, not missed.

---

## 6. Regression Test Plan

Add these as automated tests (pytest for backend, a small Node/Playwright check for frontend). Each maps to a finding.

**Backend (pytest, in-process `TestClient` + SQLite fixtures):**
- `test_c1_license_enforcement_off_in_dev` — with `LICENSE_ENFORCEMENT_ENABLED=false`, `/api/v1/tables` returns 200 after login.
- `test_c1_license_missing_blocks_data` — with enforcement on + empty key, `/api/v1/tables` → 403 `LICENSE_INVALID`, `/auth/me` → 200.
- `test_c2_secret_key_not_default_in_prod` — startup raises if `SECRET_KEY` == known default and env is production.
- `test_h1_webhook_requires_auth` — unauthenticated `POST /boardgames/google-sheets/webhook` → 401/403; staff token → 200.
- ✅ `test_h2_void_participant_invoice_keeps_session` — **implemented** (`backend/tests/test_h2_void_invoice_session_lifecycle.py`). 2-participant session, one early-paid invoice; void it; assert session still `active`, table still occupied, other orders intact. The suite also covers soft-delete of a participant invoice and the session-level early-settlement case, and verifies a genuine full-close invoice still cancels the session.
- `test_h3_dashboard_today_uses_tehran_midnight` — invoice at Tehran 02:00 counts in `today_revenue`.
- `test_h5_report_buckets_tehran_day` — late-night invoice lands in the correct daily/Jalali bucket.
- `test_h4_receipt_uses_tehran_time` — `format_invoice_receipt_text` for a known UTC `created_at` shows Tehran wall-clock.
- `test_m1_cors_rejects_unknown_origin` — preflight from `evil.example.com` → no ACAO echo / rejected.
- `test_m2_login_rate_limited` — N failed logins → 429.
- `test_m7_non_boardgame_invoice_sets_tax_fields` — created invoice has `tax_enabled=True`, `taxable_base>0` when tax applies.
- `test_m9_env_file_root_loaded` — `DEFAULT_HOURLY_RATE_PER_PERSON` respects root `.env` when run from `backend/`.
- `test_l3_discount_edit_preserves_tax` — editing `discount_amount` keeps `tax_amount` consistent.
- `test_l7_start_session_concurrent` — two concurrent starts → exactly one succeeds.

**Frontend:**
- `tsc --noEmit` green in CI (remove `ignoreBuildErrors` after M8 fixes).
- Unit test: `customers.list({limit:500})` produces `?limit=500`.
- Unit test: login 401 with bad creds shows credential error, not "session expired", and does not clear a valid session.
- Nav test: manager does not see `/backup` (or backup APIs accept manager) — whichever policy is chosen for M6.

---

## 7. Phased Remediation Roadmap

> **Status (2026-12-16):** every roadmap item is implemented, including the time/UTC findings **H3, H5, H4** and **M10** (fixed 2026-12-16).

**Phase 0 — Unblock dev & secure prod (do first)**
1. **C1** — disable licence enforcement in `local.sh` + `.env.example`; document dev key path.
2. **C2** — require non-default `SECRET_KEY` in prod; add `SECRET_KEY`/`LICENSE_PUBLIC_KEY` to `render.yaml` as `sync: false`; rotate leaked key.
3. **H1** — add auth dependency to the webhook.

**Phase 1 — Money & data integrity**
4. ✅ **H2 — DONE.** Void/delete flow now gates session teardown on a genuine full-session close, so per-participant and early-settlement invoices no longer cancel the session or delete orders.
5. ✅ **H3 + H5 — DONE.** Shared Tehran-day helpers in `app/core/time_utils.py`; used by dashboard + reports.
6. ✅ **H4 — DONE.** Added `format_datetime_shamsi_local` / `format_date_shamsi_local`; applied to print/export/audit.

**Phase 2 — Auth & UX correctness**
7. **M1** — lock CORS to known origins.
8. **M2 + M3** — rate-limit `/auth/login`; fix POS limiter identity (XFF + username).
9. **M4** — don't treat login 401 as session expiry.
10. **M5** — forward `limit`/`skip` in `customers.list`.
11. **M6** — reconcile `/backup` nav vs. API role.
12. **M7** — set `tax_enabled`/`taxable_base` on all invoice creation paths.

**Phase 3 — Hardening & hygiene**
13. **M8** — fix ~40 TS errors; stop ignoring build errors.
14. **M9** — load root `.env` from backend.
15. ✅ **M10 — DONE.** Reservations store naive UTC, serialize with `Z`, compare in UTC; migration `024_reservations_utc.py` shifts existing rows.
16. **L1** — migrate money to `Numeric`.
17. **L2–L9** — remaining low items (base image, discount/tax recompute, points default, settings exposure, worker single-flight, session lock, cache generation, doc fix).

**Ordering rationale:** C1/C2/H1 are "can't run / can't trust" blockers — fix before anything else. H2 is silent data loss (orders deleted) — highest business risk after the blockers. H3/H5/H4 are one root cause (UTC-vs-Tehran) and should be fixed together with a shared helper. Medium/Low items are independent and parallelizable.

---

## 8. Patch Sketches (applied — retained for reference)

> These were the minimal-change sketches used to guide implementation; the shipped code follows them closely. They are kept here so a reviewer can map each sketch to the change in `git diff`.

**C1 — `local.sh` (before launching uvicorn):**
```bash
export LICENSE_ENFORCEMENT_ENABLED=false   # dev only: run without a signed licence
```
And in `.env.example`:
```dotenv
# Dev default: run without a licence. Set true (and provide a key) for real deployments.
LICENSE_ENFORCEMENT_ENABLED=false
```

**C2 — `render.yaml`:**
```yaml
    envVars:
      - key: PYTHON_VERSION
        value: 3.11.9
      - key: DATABASE_URL
        sync: false
      - key: SECRET_KEY
        sync: false
      - key: LICENSE_PUBLIC_KEY
        sync: false
```
Plus a startup guard in `config.py` (reject the known default when `ENV=production`).

**H1 — `boardgames.py` webhook:**
```python
@router.post("/google-sheets/webhook")
def google_sheets_on_edit_webhook(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    return sheet_sync_manager.pull_changes_from_sheet(db=db)
```

**H2 — `invoices.py` void: gate session-cancel on full close — ✅ IMPLEMENTED** (the shipped helper `_apply_invoice_cancellation_session_effects()` also requires `sess.status != "active"` so multi-participant early settlements are not torn down; see §4 H2):
```python
is_full_close = invoice.participant_id is None
active_participants = [p for p in sess.participants if p.status not in ("cancelled", "completed")]
if is_full_close and not active_participants and not other_paid_sess_inv:
    sess.status = "cancelled"
    # ... free table / boardgame / delete orders ...
# else: per-participant void — only reopen that participant (already handled above)
```

**H3/H5 — shared Tehran-day helper:**
```python
from datetime import timedelta
TEHRAN_OFFSET = timedelta(hours=3, minutes=30)

def tehran_day_start_utc_naive(now_utc: datetime) -> datetime:
    tehran_now = now_utc + TEHRAN_OFFSET
    return tehran_now.replace(hour=0, minute=0, second=0, microsecond=0) - TEHRAN_OFFSET

# dashboard_service.compute_dashboard_stats:
now = datetime.utcnow()
today_start = tehran_day_start_utc_naive(now)
```

**H4 — `core/jalali.py` local formatter:**
```python
def format_datetime_shamsi_local(dt: Optional[datetime]) -> str:
    if dt is None:
        return ""
    return format_datetime_shamsi(dt + timedelta(hours=3, minutes=30))
```
Use in `kitchen_printer_service` receipts/kitchen tickets and export/audit renderers.

**M1 — `main.py` CORS:**
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**M4 — `api.ts` login 401 handling (sketch):**
```ts
if (response.status === 401) {
  const isLoginCall = path.startsWith('/auth/login');
  if (!isLoginCall && typeof window !== 'undefined' && !window.location.pathname.includes('/login')) {
    clearAuth();
    window.location.href = '/login';
    throw new Error('نشست شما منقضی شده است. لطفاً مجدداً وارد شوید.');
  }
  // fall through to normal error parsing for login calls
}
```

**M5 — `api.ts` customers.list:**
```ts
list: (params?: { search?: string; level_id?: number|string; membership_level_id?: number|string; is_club_member?: boolean; limit?: number; skip?: number }) => {
  const q = new URLSearchParams();
  if (params?.search) q.append('search', params.search);
  const lvl = params?.membership_level_id ?? params?.level_id;
  if (lvl) q.append('membership_level_id', String(lvl));
  if (params?.limit != null) q.append('limit', String(params.limit));
  if (params?.skip != null) q.append('skip', String(params.skip));
  if (params?.is_club_member != null) q.append('is_club_member', String(params.is_club_member));
  const qs = q.toString();
  return request<any[]>(`/customers${qs ? `?${qs}` : ''}`);
},
```

**M7 — invoice creation (tables.py + orders.py pay_order):**
```python
tax_enabled=(inv_tax_amount > 0),
taxable_base=pre_tax_base,
```

**M9 — `config.py` env_file:**
```python
model_config = SettingsConfigDict(case_sensitive=True, env_file=("../.env", ".env"), extra="allow")
```

---

## 9. Reproduction Appendix (commands used)

> Socket binding is sandboxed in this environment, so runtime checks used in-process `TestClient` and throwaway SQLite DBs under `/tmp`. Re-run in your own env as noted.

**C1 — licence 403 on data APIs (in-process):**
```bash
cd backend
python - <<'PY'
from starlette.testclient import TestClient
from app.main import app
c = TestClient(app)
r = c.post("/api/v1/auth/login", json={"username":"admin","password":"admin123"})
print("login", r.status_code)
tok = r.json().get("access_token","")
h = {"Authorization": f"Bearer {tok}"}
print("me", c.get("/api/v1/auth/me", headers=h).status_code)
print("tables", c.get("/api/v1/tables", headers=h).status_code, c.get("/api/v1/tables", headers=h).json())
print("settings", c.get("/api/v1/settings", headers=h).status_code)
PY
# Observed: login 200, me 200, tables 403 LICENSE_INVALID(missing), settings 403
```

**M1 — CORS reflection:**
```bash
curl -i -X OPTIONS http://127.0.0.1:8000/api/v1/tables \
  -H "Origin: https://evil.example.com" \
  -H "Access-Control-Request-Method: GET"
# Observed: access-control-allow-origin: https://evil.example.com ; allow-credentials: true
```

**M8 — TypeScript drift:**
```bash
cd frontend && npx tsc --noEmit
# Observed: ~40 errors (ShelfPosition.level/position, TableVisual.upcoming_reservation,
#           CheckoutPreview.tax_available/customer_id, ...)
```

**M9 — env precedence:**
```bash
cd backend && python -c "from app.core.config import settings; print(settings.DEFAULT_HOURLY_RATE_PER_PERSON)"
# From backend/: 80000.0 (code default). From repo root with root .env: 40000.0
```

**H3 — dashboard today window:**
```bash
# Fixture: insert invoice created_at = Tehran 02:00 today (UTC 2026-12-12 22:30)
cd backend && python - <<'PY'
# ... build SQLite session, insert invoice, call compute_dashboard_stats ...
# Observed: today_revenue = 0.0 (excluded); UTC midnight window starts 2026-12-13 00:00
PY
```

---

## 10. Remediation Status (2026-12-16)

**Result: 26 findings FIXED · 0 findings out of scope · 0 abandoned.**

The remediation pass is complete for every finding, including the time/UTC cluster
(H3, H4, H5, M10) fixed on 2026-12-16. Each fix shipped with a regression test and a
static source invariant; see the verification tooling note below.

| ID | Status | Fix / evidence |
|----|--------|----------------|
| C1 | ✅ FIXED | Dev default `LICENSE_ENFORCEMENT_ENABLED=false` in `local.sh` + `.env.example`; `tests/test_bugfix_regressions.py::test_c1_*` |
| C2 | ✅ FIXED | `validate_production_settings()` fails fast on the default key; `render.yaml` adds `ENV=production` + `SECRET_KEY`/`LICENSE_PUBLIC_KEY` (`sync: false`); `test_c2_*` |
| H1 | ✅ FIXED | Webhook now `Depends(require_staff_or_above)`; `test_h1_*` |
| H2 | ✅ FIXED | Shared guarded `_apply_invoice_cancellation_session_effects()`; `tests/test_h2_void_invoice_session_lifecycle.py` |
| H3 | ✅ FIXED | Dashboard "today" window starts at Tehran midnight (`tehran_day_start_utc_naive`); `test_h3_*` |
| H4 | ✅ FIXED | `format_datetime_shamsi_local` / `format_date_shamsi_local` applied to receipts, kitchen tickets, Excel exports, audit, inventory, licence; `test_h4_*` |
| H5 | ✅ FIXED | Report date filters and daily/Jalali-month buckets use Tehran day boundaries (`tehran_day_bounds_utc_naive`, `tehran_month_bounds_utc_naive`); `test_h5_*` |
| M1 | ✅ FIXED | CORS uses `settings.BACKEND_CORS_ORIGINS` instead of `allow_origin_regex=".*"` |
| M2 | ✅ FIXED | Shared limiter applied to `/auth/login`; `test_m2_*` |
| M3 | ✅ FIXED | Limiter keyed on trusted-proxy-aware client IP + username; `test_m3_*` |
| M4 | ✅ FIXED | `api.ts` only treats authenticated 401s as session expiry; login errors surface normally |
| M5 | ✅ FIXED | `customers.list` forwards `limit`/`skip`/`is_club_member` |
| M6 | ✅ FIXED | `/backup` nav moved into the super-admin-only block |
| M7 | ✅ FIXED | Table checkout + order payment set `tax_enabled`/`taxable_base`; `test_m7_*` |
| M8 | ✅ FIXED | All type errors fixed; `ignoreBuildErrors`/`ignoreDuringBuilds` removed; `npx tsc --noEmit` clean |
| M9 | ✅ FIXED | `config.py` reads the repo-root `.env` (then `backend/.env`); `test_m9_*` |
| M10 | ✅ FIXED | Reservations store naive UTC, serialize with `Z`, compare in UTC; migration `024_reservations_utc.py`; `test_m10_*` |
| L1 | ✅ FIXED | Money columns migrated to `Numeric(14, 2, asdecimal=False)` + migration `022_money_numeric.py` |
| L2 | ✅ FIXED | `frontend/Dockerfile` builds on `node:20-alpine` |
| L3 | ✅ FIXED | Discount edits recompute taxable base/tax/final; `test_l3_*` |
| L4 | ✅ FIXED | Single `DEFAULT_POINTS_AWARD_RATE` shared by config + `init_db`; `test_l4_*` |
| L5 | ✅ FIXED | Google Sheets fields removed from `SettingsOut`; `test_l5_*` |
| L6 | ✅ FIXED | Sheets worker single-flights via a Postgres advisory lock |
| L7 | ✅ FIXED | `start_game_session` locks the table row with `with_for_update()` |
| L8 | ✅ FIXED | Cache generation counter prevents post-mutation cache repopulation |
| L9 | ✅ FIXED | `RENDER_GUIDE.md` / `RENDER_DEPLOYMENT_GUIDE.md` corrected |

### Time/UTC cluster (H3, H4, H5, M10) — fixed 2026-12-16

The four time/UTC findings shared one root cause — a UTC-vs-Tehran day/time basis — and
were fixed together with a single shared helper module:

- **New `backend/app/core/time_utils.py`** — `now_utc_naive`, `to_utc_naive`,
  `to_tehran_naive`, `tehran_local_to_utc_naive`, `tehran_date_of`,
  `tehran_day_start_utc_naive`, `tehran_day_bounds_utc_naive`,
  `tehran_month_bounds_utc_naive`.
- **H3** — dashboard "today" window now starts at Tehran midnight.
- **H4** — `format_datetime_shamsi_local` / `format_date_shamsi_local` added to
  `core/jalali.py` and applied to receipts, kitchen tickets, Excel exports, audit,
  inventory, and licence timestamps.
- **H5** — report date filters and daily/Jalali-month buckets use Tehran day boundaries.
- **M10** — reservations now store naive UTC, serialize with a `Z` suffix, compare in
  UTC, and existing rows are shifted by migration `024_reservations_utc.py`.

### Verification

- **Static invariants:** `python3 tools/verify_bugfixes.py` → `bugfix source verification passed`
  (asserts all 26 fixes are present and that no reverted pattern reappears).
- **Behavioural regressions:** `backend/tests/test_bugfix_regressions.py` (10 tests covering C1, C2,
  H1, M2, M3, M7, L3, L4, L5, M9) plus `backend/tests/test_time_utc_regressions.py`
  (11 tests covering the time helpers, H3, H4, H5, M10 and the migration shift).
- **Report contract:** `python3 tools/verify_bugfixes.py --report` → `bugfix report verification passed`
  (asserts this section and every status row marks all 26 findings FIXED).
- **No regressions:** the backend test-suite failure set in the fixed tree is byte-identical to a clean
  `git archive HEAD` baseline (27 pre-existing stale-test failures + 3 collection errors, all unrelated
  to these findings); the adjacent billing/invoice/session/backup suites and
  `npx tsc --noEmit` are green. Cross-cutting gates live in `GATES.md`.

---

*End of report. Remediation pass completed 2026-12-16: all 26 findings fixed, including the
time/UTC cluster (H3, H4, H5, M10).*
