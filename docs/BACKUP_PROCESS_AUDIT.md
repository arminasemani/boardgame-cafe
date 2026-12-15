# Backup & Restore Process Audit (JSON Backup)

**Document type:** Engineering audit / implementation reference
**Scope:** Application-level JSON backup and restore (`/api/v1/backup/*`)
**Audited on:** 2026-12-13
**Primary source:** `backend/app/api/v1/backup.py`
**Related files:** `frontend/src/app/backup/page.tsx`, `frontend/src/lib/api.ts`, `backend/app/models/*`, `backend/alembic/versions/*`, `update.sh`, `update.ps1`
**Status:** Living document — update this file whenever a model, migration, or backup endpoint changes.

---

## 1. Executive Summary

The project has a working application-level JSON backup/restore feature. It exports 44 of the 48 tables that currently exist in the database. Four tables are **completely missing from the backup bundle**, and several restore-safety guarantees are incomplete.

| Metric | Value |
|---|---|
| Tables in database | 48 |
| Tables exported by `MODELS_IN_ORDER` | 44 |
| Tables missing from JSON backup | **4** |
| Backup format version | `"1.0"` (hardcoded, never validated) |
| Schema/migration version stored in bundle | **No** |
| Checksum / integrity hash | **No** |
| Pre-restore automatic safety backup | **No** |
| Restore report (skipped/nullified rows) | **No** |

**Missing tables:**

1. `staff_account_transactions` — immutable staff financial ledger (`حساب پرسنلی`)
2. `product_printers` — product → kitchen printer routing
3. `license_state` — license activation, expiry, anti-rollback watermark
4. `license_audit_logs` — license audit trail

**Consequence in one sentence:** a restore can silently lose the staff ledger, printer routing, and license state, and can leave stale rows in those four tables because the wipe phase also only covers the same 44 tables.

The sections below document what exists, what is missing, the impact of each gap, and a concrete implementation checklist for the next iteration.

---

## 2. System Overview

There are **two independent backup mechanisms** in this project. They must not be confused.

| Mechanism | Where | Format | Coverage | Purpose |
|---|---|---|---|---|
| Application JSON backup | `backend/app/api/v1/backup.py` | JSON bundle | 44/48 tables (application data) | In-app export/import by admin |
| Pre-update SQL dump | `update.sh`, `update.ps1` | `pg_dump` SQL | Full PostgreSQL database | Safety net before deployments |

The JSON backup is **data-only**. It does not contain `.env`, Docker volumes, PostgreSQL roles, extensions, indexes, triggers, or migration state. A full disaster-recovery strategy still requires `pg_dump`/volume snapshots.

### 2.1 API surface

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/backup/status` | admin | Per-table row counts + backup directory |
| `POST` | `/api/v1/backup/export` | admin | Build bundle, optionally write to server path, return bundle |
| `GET` | `/api/v1/backup/download` | admin (Bearer or `?token=`) | Stream bundle as `.json` attachment |
| `POST` | `/api/v1/backup/import` | admin | Restore from `file_path` or inline `backup_data` |
| `POST` | `/api/v1/backup/upload` | admin | Restore from multipart `.json` upload |

All endpoints are registered in `backend/app/api/v1/__init__.py`.

### 2.2 Frontend surface

`frontend/src/app/backup/page.tsx` implements four flows:

1. Export to a server path (`api.backup.export`).
2. Direct browser download (`api.backup.downloadBlob`).
3. Restore from a server path (`api.backup.import` with `file_path`).
4. Upload a local JSON file — tries inline `backup_data` first, then falls back to multipart `/upload`.

`frontend/src/lib/api.ts` exposes the `backup` client object and builds the download URL. Note that it appends the JWT as a query parameter (`?token=...`) in addition to the `Authorization` header.

---

## 3. Backup Bundle Format

Produced by `dump_all_data()` (`backend/app/api/v1/backup.py:183`):

```json
{
  "version": "1.0",
  "timestamp": "2026-12-13T10:20:30.123456",
  "system": "Boardgame Cafe ERP Backup",
  "counts": {
    "users": 3,
    "boardgames": 98,
    "...": 0
  },
  "data": {
    "users": [ { "id": 1, "username": "admin", "...": "..." } ],
    "boardgames": [ { "id": 1, "personnel_ids": [2], "personnel": [], "personnel_json": "[]", "...": "..." } ],
    "...": []
  }
}
```

### 3.1 Field semantics

| Field | Meaning | Notes |
|---|---|---|
| `version` | Bundle format version | Hardcoded `"1.0"`; never read or validated on restore |
| `timestamp` | Export time | `datetime.utcnow().isoformat()` — **no timezone suffix**, inconsistent with row timestamps |
| `system` | Human-readable marker | Not validated |
| `counts` | Row count per table | Recalculated for `boardgame_personnel`; not verified on restore |
| `data` | Table name → array of row objects | Only tables in `MODELS_IN_ORDER` |

### 3.2 Row serialization

`row_to_dict()` (`backup.py:123`) dumps every SQLAlchemy column via `serialize_val()` (`backup.py:111`):

- `Decimal` → `float` (**lossy**; see BK-06)
- `datetime` → ISO-8601 with `Z` suffix (naive UTC)
- `date` → ISO date string
- `bool`, `int`, `str`, `None` → unchanged
- `Boardgame` rows additionally get `personnel_ids`, `personnel`, and `personnel_json`

`deserialize_val()` (`backup.py:133`) converts back by inspecting `str(column.type)`. This is fragile for dialect-specific type names and unknown types (see BK-20).

### 3.3 Legacy formats accepted on restore

`extract_data_section()` (`backup.py:226`) accepts:

- `{ "data": { ... } }`
- `{ "backup_bundle": { "data": { ... } } }`
- `{ "backup_data": { "data": { ... } } }`
- `{ "tables": { ... } }`
- A flat object whose keys are known table names

It also detects accidental "Not authenticated" error JSON and raises a clear error. This is a good defensive feature.

### 3.4 Backward Compatibility — Reading Older Bundle Files

This section answers a specific question: **can the current/updated backup system read backup JSON files produced by older versions?**

**Short answer:** the current reader can, but only because it ignores `version` and tolerates missing tables/columns. There is no formal compatibility contract, no version policy, and no fixture-based test with real old bundles. This must be made explicit before introducing bundle v2.

#### 3.4.1 Verified current behavior

| Old-file characteristic | Current behavior | Evidence |
|---|---|---|
| `version` is `"1.0"` | Accepted; value is never read | `dump_all_data()` writes it; `restore_all_data()` never checks it |
| `version` is missing | Accepted | No version lookup anywhere in the restore path |
| Wrapper is `data`, `backup_bundle`, `backup_data`, `tables`, or flat table keys | Accepted | `extract_data_section()` (`backup.py:226`) |
| Bundle predates a table (e.g. `boardgame_personnel`, `google_sheets_sync_queue`, `inventory_batches`, `payment_methods`, `kitchen_printers`) | Missing key becomes an empty list; restore continues | `records = data_section.get(tbl_name, [])` (`backup.py:379`) |
| Bundle predates a column added later | Column is omitted from the INSERT; SQLAlchemy model default applies | `dict_to_row()` only passes keys present in the row (`backup.py:176`) |
| Bundle has no `boardgame_personnel` rows | Personnel reconstructed from `boardgames.personnel`, `personnel_ids`, `personnel_json` | `backup.py:540-650` |
| Historical rows stored `employee_id` in a `users` FK column | Remapped to the employee's `user_id` | `emp_id_to_user_id` map (`backup.py:350`) |
| Table key names | Stable since the first commit; only ordering and table additions changed | `git log -p -- backend/app/api/v1/backup.py` |

The first committed version of `MODELS_IN_ORDER` had ~33 tables. A bundle from that era restores today because every table added since then is simply absent from the file and therefore restored as zero rows.

#### 3.4.2 Why this is not yet a guarantee

The compatibility above is **emergent, not designed**:

- No code rejects unknown `version` values, so a future v2 reader could accidentally treat v1 data as v2.
- A new **NOT NULL column without a Python-side default** would break old bundles. Current additions are safe (`employees.account_balance` default `0.0`, `order_items.version` default `1`, `kitchen_printers.is_invoice_selected` default `False`, `payments.notes`/`payment_methods.pos_port` nullable), but nothing enforces this rule.
- Old bundles can contain duplicate values that newer unique constraints reject (BK-10).
- Old bundles lacking `boardgame_personnel` trigger reconstruction, which can fabricate rows (BK-23).
- There are no checked-in fixture files representing real v1 bundles, and the test plan only says "legacy bundle" without defining the fixtures.

#### 3.4.3 Compatibility matrix (current reader vs. required v2 reader)

| Input bundle | Current reader | Required behavior for bundle v2 reader |
|---|---|---|
| v1 with `data` wrapper | ✅ restores | ✅ accept and normalize in memory |
| v1 with `backup_bundle` / `backup_data` / `tables` / flat keys | ✅ restores | ✅ accept |
| v1 without `version` | ✅ restores | ✅ treat as `1.0` |
| v1 missing tables added later | ✅ empty tables | ✅ empty tables + report them |
| v1 missing columns added later | ✅ model defaults | ✅ model defaults + report them |
| v1 with duplicate unique values | ⚠️ may abort restore | ✅ deterministic dedupe or explicit failure report |
| v2 bundle read by old v1 code | ⚠️ version ignored; unknown keys dropped | Out of scope (old code cannot be changed) |
| Truncated/corrupted JSON | ⚠️ only JSON parse error | ❌ reject before writing (checksum) |

#### 3.4.4 Required version policy for bundle v2

1. Reader accepts `bundle_format_version` values **absent**, `"1.0"`, and `"2.0"`; unknown major versions are rejected with a clear message.
2. v1 bundles are normalized into the internal v2 model in memory (no checksum required; `schema_version` marked `"legacy"`).
3. The reader must **never require** tables or columns that did not exist in the bundle's era.
4. Any new NOT NULL column must have a Python-side default or be nullable; add a CI check that fails when a new NOT NULL no-default column is introduced without a backup migration rule.
5. New exports are written as v2 only; the v1 reader remains supported until an explicit deprecation date documented here.
6. Check in fixture files: `tests/fixtures/backup_v1_minimal.json`, `tests/fixtures/backup_v1_full.json`, and `tests/fixtures/backup_v2_full.json`.

---

## 4. Table Coverage Matrix

Legend: ✅ exported/restored · ❌ missing · ⚠️ exported with special handling

### 4.1 Tables included in `MODELS_IN_ORDER` (44)

| # | Table | Model | Status | Notes |
|---|---|---|---|---|
| 1 | `users` | `User` | ✅ | `email` deduped on restore; `username` unique not deduped |
| 2 | `employees` | `Employee` | ✅ | `phone` unique NOT NULL not deduped |
| 3 | `employee_shifts` | `EmployeeShift` | ✅ | |
| 4 | `membership_levels` | `MembershipLevel` | ✅ | `name` unique not deduped |
| 5 | `table_groups` | `TableGroup` | ✅ | `name` unique not deduped |
| 6 | `cafe_tables` | `CafeTable` | ⚠️ | `current_session_id` deferred; `table_number` unique not deduped |
| 7 | `customers` | `Customer` | ✅ | `phone` deduped |
| 8 | `customer_visits` | `CustomerVisit` | ✅ | |
| 9 | `shelves` | `Shelf` | ✅ | `name` unique not deduped |
| 10 | `shelf_positions` | `ShelfPosition` | ✅ | composite unique not deduped |
| 11 | `boardgames` | `Boardgame` | ⚠️ | personnel reconstructed from 3 fields; `qr_code_identifier` unique not deduped |
| 12 | `boardgame_personnel` | `BoardgamePersonnel` | ⚠️ | synthetic rows may be fabricated; pair dedupe |
| 13 | `google_sheets_sync_queue` | `GoogleSheetsSyncQueue` | ✅ | |
| 14 | `game_sessions` | `GameSession` | ✅ | non-nullable orphan fallback |
| 15 | `game_session_segments` | `GameSessionSegment` | ✅ | non-nullable orphan fallback |
| 16 | `session_participants` | `SessionParticipant` | ✅ | `SessionPlayer` is an alias, not a table |
| 17 | `checkouts` | `Checkout` | ✅ | `session_id` unique not deduped |
| 18 | `reservations` | `Reservation` | ✅ | non-nullable orphan fallback |
| 19 | `products` | `Product` | ✅ | |
| 20 | `inventory_items` | `InventoryItem` | ✅ | `Numeric` precision loss |
| 21 | `stock_receipts` | `StockReceipt` | ✅ | `receipt_number` unique not deduped |
| 22 | `stock_receipt_lines` | `StockReceiptLine` | ✅ | |
| 23 | `inventory_batches` | `InventoryBatch` | ✅ | `batch_number` unique not deduped |
| 24 | `recipes` | `Recipe` | ✅ | `product_id` unique not deduped |
| 25 | `recipe_ingredients` | `RecipeIngredient` | ✅ | |
| 26 | `shopping_list_entries` | `ShoppingListEntry` | ✅ | |
| 27 | `game_service_items` | `GameServiceItem` | ✅ | |
| 28 | `session_game_services` | `SessionGameService` | ✅ | |
| 29 | `orders` | `Order` | ✅ | |
| 30 | `order_items` | `OrderItem` | ✅ | |
| 31 | `invoices` | `Invoice` | ✅ | `invoice_number` unique not deduped |
| 32 | `invoice_items` | `InvoiceItem` | ✅ | |
| 33 | `customer_points_transactions` | `CustomerPointsTransaction` | ⚠️ | special FK rules for `session_id`/`order_id` |
| 34 | `invoice_inventory_processings` | `InvoiceInventoryProcessing` | ✅ | |
| 35 | `inventory_transactions` | `InventoryTransaction` | ⚠️ | self-FK `original_transaction_id` deferred |
| 36 | `inventory_batch_allocations` | `InventoryBatchAllocation` | ⚠️ | `reversal_transaction_id` deferred |
| 37 | `inventory_discrepancies` | `InventoryDiscrepancy` | ✅ | |
| 38 | `payments` | `Payment` | ✅ | |
| 39 | `payment_methods` | `PaymentMethod` | ✅ | `code` unique not deduped |
| 40 | `kitchen_printers` | `KitchenPrinter` | ✅ | |
| 41 | `kitchen_tickets` | `KitchenTicket` | ✅ | `ticket_number` unique not deduped |
| 42 | `kitchen_ticket_dispatches` | `KitchenTicketDispatch` | ✅ | |
| 43 | `settings` | `AppSetting` | ✅ | `key` deduped |
| 44 | `audit_logs` | `AuditLog` | ✅ | can grow large; no exclusion option |

### 4.2 Tables present in the database but missing from the bundle (4)

| # | Table | Model | Status | Impact |
|---|---|---|---|---|
| 45 | `staff_account_transactions` | `StaffAccountTransaction` | ❌ | Staff ledger history and idempotency keys lost |
| 46 | `product_printers` | `ProductPrinter` | ❌ | Product→printer routing lost |
| 47 | `license_state` | `LicenseState` | ❌ | License activation/expiry/anti-rollback watermark lost |
| 48 | `license_audit_logs` | `LicenseAuditLog` | ❌ | License audit trail lost |

### 4.3 How coverage was verified

```bash
# 1. Extract tables listed in MODELS_IN_ORDER
python3 - <<'EOF'
import re
src = open('backend/app/api/v1/backup.py').read()
block = src.split('MODELS_IN_ORDER = [')[1].split(']')[0]
listed = set(re.findall(r'\("([a-z_]+)"', block))
print(len(listed), sorted(listed))
EOF

# 2. Compare against the live schema
sqlite3 backend/boardgame_cafe.db ".tables"

# 3. Compare against SQLAlchemy metadata
cd backend && python3 -c "import app.models; from app.core.database import Base; print(sorted(Base.metadata.tables))"
```

Result: `in DB not in backup: ['license_audit_logs', 'license_state', 'product_printers', 'staff_account_transactions']`.

---

## 5. Export Process (What Exists)

### 5.1 Flow

1. `export_backup()` (`backup.py:753`) resolves the optional target path with `_resolve_safe_backup_path()`.
2. `dump_all_data(db)` iterates `MODELS_IN_ORDER` in dependency order.
3. For each model: `db.query(model_cls).all()` → `row_to_dict()` per row.
4. `boardgame_personnel` is back-filled from `boardgames.personnel` / `personnel_json` if missing.
5. Bundle is returned in the response and, if a path was given, written with `json.dump(..., indent=2)`.
6. `log_action(..., action="BACKUP_EXPORT")` records the operation.

`download_backup_file()` (`backup.py:796`) rebuilds the bundle and returns it as an attachment; it logs `BACKUP_DOWNLOAD`.

### 5.2 Strengths

- Dependency-ordered table list (`MODELS_IN_ORDER`).
- Path traversal protection: rejects `..`, requires `.json`, and confines paths to `SAFE_BACKUP_DIR` via `realpath` (`backup.py:43`).
- Admin-only authorization on every endpoint.
- Audit logging for export/download/restore.
- Legacy bundle shape support.
- Boardgame personnel resilience logic so trainer assignments survive older bundles.

### 5.3 Export gaps

| ID | Gap | Impact |
|---|---|---|
| BK-13 | Full-table `.all()` loads and double serialization (`data` + `backup_bundle`) | Memory/network blow-up; OOM risk on large installs |
| BK-14 | No consistent snapshot (no `REPEATABLE READ` transaction) | Concurrent writes can produce cross-table inconsistencies |
| BK-15 | Non-atomic file write (`open(..., "w")`) | Crash/disk-full leaves a truncated backup file |
| BK-16 | `SAFE_BACKUP_DIR = os.getcwd()/backups` computed at import | Depends on process CWD; differs across launch modes |
| BK-27 | Export response returns the entire DB twice even when saving server-side | Unnecessary exposure and bandwidth |
| BK-39 | No compression | Large JSON files |
| BK-40 | Download builds the whole string in memory (`Response(content=...)`) | High memory for large DBs |

---

## 6. Restore Process (What Exists)

### 6.1 Flow

`restore_all_data()` (`backup.py:303`):

1. `extract_data_section()` normalizes the bundle shape.
2. If `wipe_existing=True`, refuses bundles without `users` to avoid locking the system.
3. Ensures `boardgame_personnel` and `google_sheets_sync_queue` tables exist.
4. Attempts `SET session_replication_role = 'replica'` to disable FK triggers (PostgreSQL).
5. Wipe phase:
   - Nulls `cafe_tables.current_session_id`, `inventory_transactions.original_transaction_id`, `inventory_batch_allocations.reversal_transaction_id`.
   - Deletes rows from every model in `reversed(MODELS_IN_ORDER)`.
6. Insert phase, table by table:
   - Normalizes primary keys; skips duplicate PKs.
   - Sanitizes duplicate/empty `customers.phone`, `users.email`, `settings.key`.
   - Defers circular/self FKs (`cafe_tables.current_session_id`, `inventory_transactions.original_transaction_id`, `inventory_batch_allocations.reversal_transaction_id`).
   - Validates every FK against IDs already inserted:
     - remaps `employee.id` stored in a `users` FK column to `user_id`;
     - moves `boardgame_personnel.user_id` to `employee_id` when it is actually an employee ID;
     - nulls nullable dangling FKs;
     - for non-nullable FKs, falls back to `min(target_ids)` for sessions/reservations/segments or users, otherwise skips the row.
   - Dedupes `boardgame_personnel` pairs.
7. Reconstructs boardgame personnel from `personnel`, `personnel_json`, and `personnel_ids`.
8. Rewrites `boardgames.personnel_json` for every boardgame.
9. Re-applies deferred FK values.
10. Commits, invalidates settings cache.
11. Resets PostgreSQL sequences for every table in `MODELS_IN_ORDER`.
12. Restores `session_replication_role = 'origin'` in `finally`.

`import_backup()` (`backup.py:851`) and `upload_backup_file()` (`backup.py:909`) wrap this and log `BACKUP_RESTORE` / `BACKUP_UPLOAD_RESTORE`.

### 6.2 Strengths

- Wipe + insert is a single transaction; unexpected errors roll back.
- FK self-healing prevents most orphan-related failures.
- Circular/self FK deferral is handled explicitly.
- Legacy employee-ID-in-user-column data is repaired.
- Boardgame trainer data has multiple recovery paths.
- Settings cache is invalidated after restore.
- PostgreSQL sequences are reset to `max(id)`.

### 6.3 Restore gaps

| ID | Gap | Impact |
|---|---|---|
| BK-04 | Wipe covers only the 44 listed tables | The 4 missing tables keep stale rows while their parents are deleted → orphans/FK errors or inconsistent data |
| BK-05 | Sequence reset covers only the 44 listed tables | Next insert into `staff_account_transactions`/`product_printers`/license tables can collide on PK |
| BK-07 | No schema/migration version check | Newer backup on older code silently drops columns or fails on NOT NULL columns |
| BK-09 | Silent data loss: nullified FKs, skipped rows, remapped IDs | Operator sees "success" but rows may be missing or altered |
| BK-10 | Unique-constraint handling only for 3 columns | `username`, `employees.phone`, `invoice_number`, `ticket_number`, etc. can abort the whole restore |
| BK-11 | No automatic pre-restore safety backup | No rollback file if the restored data is wrong |
| BK-12 | No checksum/count validation | Corrupt or tampered bundles can be applied |
| BK-18 | Plaintext secrets/PII in bundle | `hashed_password`, customer phones, license token (once added), audit logs |
| BK-22 | No dry-run/preview endpoint | Cannot validate a bundle before destructive restore |
| BK-23 | Synthetic `boardgame_personnel` rows | May fabricate rows with generated IDs and default `role_note` |
| BK-25 | `session_replication_role` requires PostgreSQL superuser | Failure is swallowed; restore then relies on ordering only |
| BK-26 | SQLite has no sequence reset | Relies on implicit max(id)+1; `AUTOINCREMENT` tables can collide |
| BK-31 | Frontend suggests `/tmp/...` but server rejects paths outside `backups/` | Confusing UX |
| BK-35 | `wipe_existing=False` merge semantics undocumented and weakly validated | Partial merge can create duplicates or FK surprises |

---

## 7. Detailed Gap Analysis

### 7.1 Critical

#### BK-01 — `staff_account_transactions` is not backed up

- **Where:** `MODELS_IN_ORDER` (`backup.py:64`) omits `StaffAccountTransaction`.
- **What is lost:** every immutable ledger row (`amount`, `old_balance`, `new_balance`, `difference`, `balance_after`, `transaction_type`, `source`, `reason`, `actor`, `idempotency_key`, `created_at`).
- **Why it matters:** `employees.account_balance` is restored, but the ledger that explains it is not. The staff-account report and audit trail become incomplete. Losing `idempotency_key` also removes duplicate-posting protection for historical settlements.
- **Related code:** `backend/app/models/staff_account.py`, `backend/app/api/v1/staff_accounts.py`.

#### BK-02 — `product_printers` is not backed up

- **Where:** `ProductPrinter` is imported nowhere in `backup.py`.
- **What is lost:** which kitchen printers each product routes to.
- **Why it matters:** after restore, kitchen tickets may be sent to the wrong printer or nowhere. `_sync_product_printers()` in `backend/app/api/v1/products.py` recreates links only when a product is edited.

#### BK-03 — `license_state` and `license_audit_logs` are not backed up

- **Where:** `LicenseState` / `LicenseAuditLog` are omitted.
- **What is lost:** activation data, expiry, `last_seen_utc` anti-rollback watermark, `watermark_mac`, clock-tamper flags, and the license audit trail.
- **Why it matters:** after restore, the installation may require re-activation, or the anti-rollback protection may reset. The audit trail disappears from the UI (`/api/v1/license` reads `LicenseAuditLog`).
- **Security note:** `license_state.license_token` is a signed token stored in plaintext. If this table is added to backups, the bundle becomes license-sensitive and must be protected/encrypted. Decide explicitly whether license state should be portable or installation-bound, and document the decision.

#### BK-04 — Wipe phase does not cover all tables

- **Where:** `for tbl, model in reversed(MODELS_IN_ORDER)` (`backup.py:340`).
- **Effect:** restoring a backup leaves old `staff_account_transactions`, `product_printers`, `license_state`, and `license_audit_logs` rows in place while `employees`, `products`, `kitchen_printers`, and `invoices` are deleted and reinserted. Depending on IDs and FK enforcement this produces either orphan rows or FK violations.
- **Fix:** wipe and sequence-reset must use the same registry as export.

#### BK-05 — Sequence reset is incomplete

- **Where:** sequence loop iterates `MODELS_IN_ORDER` (`backup.py:684`).
- **Effect:** `staff_account_transactions.id`, `product_printers.id`, `license_state.id`, and `license_audit_logs.id` sequences are not advanced. The next insert can reuse an existing PK and fail.

#### BK-06 — Financial/inventory precision loss

- **Where:** `serialize_val()` converts `Decimal` to `float` (`backup.py:112`).
- **Affected columns:** all `Numeric(14,3)`, `Numeric(14,2)`, `Numeric(16,2)`, `Numeric(10,3)`, `Numeric(5,2)` columns in `inventory.py` (quantities, unit costs, batch costs, allocations, discrepancies).
- **Effect:** `Decimal("0.1")` becomes `0.1` float; restoring via `Decimal(str(float))` cannot recover the exact original value. Repeated export/restore cycles can drift.
- **Fix:** serialize `Decimal` as a string (e.g. `"0.100"`) and deserialize with `Decimal(value)`.

#### BK-07 — No schema/version compatibility contract

- **Where:** `version` is hardcoded (`backup.py:219`) and never read.
- **Effect:** a backup from a newer release can be restored into older code. `dict_to_row()` silently ignores unknown columns; missing NOT NULL columns fall back to model defaults or `None`, which can corrupt data or fail late.
- **Fix:** store `bundle_format_version`, `app_version`, and `alembic_revision`; validate on restore and refuse incompatible bundles with a clear message.

#### BK-08 — No integrity verification

- **Where:** no checksum, no `counts` validation, no schema validation.
- **Effect:** a truncated or hand-edited bundle can be applied. `counts` is informational only.
- **Fix:** add `sha256` over canonicalized `data`, verify before restore, and compare restored counts with declared counts.

#### BK-09 — Silent data loss during restore

- **Where:** nullable dangling FKs are set to `NULL`; non-nullable orphans are skipped; employee IDs are remapped (`backup.py:430-520`).
- **Effect:** the response reports only `inserted_for_table`. The operator cannot tell that, for example, 12 invoices were dropped or 40 customer links were nulled.
- **Fix:** return a structured restore report: per table `inserted`, `skipped`, `nullified_fk`, `remapped_fk`, and reasons.

#### BK-10 — Unique-constraint coverage is incomplete

- **Where:** only `customers.phone`, `users.email`, `settings.key` are sanitized (`backup.py:410-430`). `seen_unique_vals` declares keys for `username`, `qr_code_identifier`, `code`, `ticket_number`, `invoice_number`, `receipt_number`, `batch_number`, `transaction_number`, but they are never used.
- **Effect:** duplicate unique values inside a bundle (or a merge into a non-empty DB) raise `IntegrityError`, aborting the entire restore.
- **Fix:** derive unique constraints from SQLAlchemy metadata and enforce them generically; or fail fast with a precise error listing conflicting rows.

#### BK-11 — No pre-restore safety backup

- **Where:** `import_backup()` / `upload_backup_file()` go straight to `restore_all_data()`.
- **Effect:** if the wrong file is restored, there is no automatic recovery point.
- **Fix:** before wiping, write an automatic `pre_restore_<timestamp>.json` (and optionally a `pg_dump`) unless explicitly disabled.

### 7.2 High

#### BK-12 — No dry-run / validation endpoint

Operators cannot preview what a bundle will insert, skip, or nullify. Add `POST /backup/validate` returning the same report without writing.

#### BK-13 — Memory and payload amplification

- `db.query(model).all()` materializes every table.
- `Boardgame.personnel` is a Python property that touches `personnel_links`, causing per-row lazy loads.
- `export_backup()` returns both `data` and `backup_bundle` (same object serialized twice).
- `download_backup_file()` builds one giant string.

**Fix:** stream per-table rows, use `selectinload`/`joinedload` for personnel, return only `backup_bundle`, and use `StreamingResponse`.

#### BK-14 — No consistent snapshot

Reads happen outside an explicit isolation level. On PostgreSQL, use a read-only `REPEATABLE READ` transaction; on SQLite, use a single read transaction. Otherwise an invoice can be exported without its items if a concurrent checkout commits mid-export.

#### BK-15 — Non-atomic file write

Write to `path.tmp`, `flush` + `fsync`, then `os.replace()`. This prevents truncated backups on crash or full disk.

#### BK-16 — CWD-dependent backup directory

`SAFE_BACKUP_DIR` is computed at import from `os.getcwd()`. If the app is started from the repo root instead of `backend/`, backups land in a different directory and the API rejects paths the operator expects. Move this to configuration (e.g. `BACKUP_DIR` env var) and resolve it once at startup.

#### BK-17 — JWT in query string

`/backup/download?token=...` leaks tokens into access logs, proxies, and browser history. The frontend already sends `Authorization: Bearer`. Prefer header-only auth; if a query token is required for direct links, use a short-lived single-use download token.

#### BK-18 — Secrets and PII in plaintext

The bundle contains:

- `users.hashed_password` (offline-crackable if weak),
- customer names/phones,
- full `audit_logs`,
- `license_state.license_token` once BK-03 is fixed.

Document handling requirements and add optional encryption (e.g. `age`/GPG) and an export mode that redacts audit logs.

#### BK-19 — No retention/rotation

`backend/backups` grows without limit. Add retention policy (keep N daily + M monthly) and an admin-visible list/delete endpoint.

#### BK-20 — Fragile type detection

`deserialize_val()` matches substrings in `str(col.type)`. Dialect-specific names (`DOUBLE PRECISION`, `TIMESTAMP WITH TIME ZONE`, `JSONB`, `ARRAY`, `ENUM`) are not handled. Prefer SQLAlchemy type classes (`isinstance(col.type, Numeric)`, `DateTime`, `Date`, `Boolean`) and explicit handling for `JSON`/`ARRAY`.

#### BK-21 — `dict_to_row()` ignores schema drift

Unknown keys are dropped silently; missing NOT NULL columns are not detected. Add validation against `model_cls.__table__.columns` and report unknown/missing fields.

#### BK-23 — Synthetic boardgame personnel

`dump_all_data()` appends generated `boardgame_personnel` rows with `id = max+1`, `role_note = "آموزش‌دهنده (Game Master)"`, and `created_at = now`. Restore also recreates rows from `personnel_ids`/`personnel_json`. This is resilient but can fabricate records that never existed. Keep it, but mark provenance (`source: "reconstructed"`) or restrict it to legacy bundles.

#### BK-24 — Timestamp consistency

`timestamp` has no `Z` while row datetimes do. Also `datetime.utcnow()` is deprecated in Python 3.12+. Use `datetime.now(timezone.utc)` and emit `...Z` everywhere.

#### BK-25 — FK trigger disabling requires superuser

`SET session_replication_role = 'replica'` fails silently for non-superuser roles. The restore then depends entirely on insert order and FK self-healing. Either require/document superuser for restore or implement a topological insert order that never needs trigger disabling.

#### BK-26 — SQLite sequence handling

`pg_get_serial_sequence` does not exist on SQLite; each table's reset fails and is swallowed. SQLite's implicit `max(id)+1` usually works, but `AUTOINCREMENT` tables rely on `sqlite_sequence`. Add a dialect-specific branch.

#### BK-28 — Status/UI do not reveal missing tables

`GET /backup/status` and the export result only list the 44 tables, so the gap is invisible to operators.

#### BK-29 — Frontend labels incomplete

`tableLabels` in `frontend/src/app/backup/page.tsx` has 42 keys. Missing labels: `boardgame_personnel`, `google_sheets_sync_queue` (and the 4 missing tables once added). Raw keys are shown in the UI.

#### BK-30 — No coverage test

`backend/tests/test_business_logic.py` hardcodes a partial table list. No test asserts that `MODELS_IN_ORDER` equals `Base.metadata.tables`. This is why the 4-table drift went unnoticed.

### 7.3 Medium / Low

| ID | Gap | Recommendation |
|---|---|---|
| BK-31 | Frontend placeholder `/tmp/...` conflicts with server path policy | Show the actual `backup_dir` from `/status` and validate client-side |
| BK-32 | No request/upload size limit | Add `Content-Length` limit and streaming upload |
| BK-33 | Upload reads entire file into memory | Stream to temp file, then parse |
| BK-34 | Restore audit log uses fallback user id | Already handled; keep |
| BK-35 | Merge mode (`wipe_existing=False`) weakly defined | Document semantics or remove the option |
| BK-36 | JSON backup is data-only | Document explicitly; keep `pg_dump` for DR |
| BK-37 | Two backup mechanisms diverge | Cross-reference both in ops docs |
| BK-38 | No metrics/alerts for backup failures | Add structured logs and a health check |
| BK-39 | No compression | Add `.json.gz` option |
| BK-40 | Download builds full string | Use `StreamingResponse` |

---

## 8. Recommended Target Design

### 8.1 Single table registry

Replace the hand-maintained `MODELS_IN_ORDER` with one registry used by export, wipe, sequence reset, status, and tests:

```python
@dataclass(frozen=True)
class BackupTable:
    name: str
    model: type
    include: bool = True
    sensitive: bool = False
    export_policy: str = "full"   # full | redact | exclude

BACKUP_TABLES: list[BackupTable] = [...]
```

Add a startup assertion (or test) that `{t.name for t in BACKUP_TABLES if t.include} == set(Base.metadata.tables) - {"alembic_version"}`.

### 8.2 Bundle v2

```json
{
  "bundle_format_version": "2.0",
  "app_version": "x.y.z",
  "alembic_revision": "017_staff_accounts_multi_payment",
  "created_at": "2026-12-13T10:20:30Z",
  "database_dialect": "postgresql",
  "counts": { "...": 0 },
  "checksum": { "algorithm": "sha256", "value": "..." },
  "data": { "...": [] }
}
```

### 8.3 Export pipeline

1. Open a read-only transaction (`REPEATABLE READ` on PostgreSQL).
2. Iterate the registry in dependency order; stream rows per table.
3. Serialize `Decimal` as strings, datetimes as UTC `...Z`.
4. Compute counts and checksum incrementally.
5. Write to `*.tmp`, `fsync`, `os.replace`.
6. Optionally gzip/encrypt.
7. Return metadata + download link instead of the full payload when saving server-side.

### 8.4 Restore pipeline

1. Validate format version, app version, alembic revision, checksum, and counts.
2. Create a pre-restore safety backup.
3. Run a dry-run pass to produce a restore report (inserted/skipped/nullified/remapped).
4. Wipe all registry tables.
5. Insert in dependency order with generic unique-constraint handling.
6. Re-apply deferred FKs.
7. Reset sequences for every table (dialect-aware).
8. Commit, invalidate caches, write audit log with the report.
9. Return the report to the UI.

### 8.5 Version Migration Policy (v1 → v2)

Bundle v2 must remain able to read every v1 file. Implement this as an explicit in-memory migration, not as implicit tolerance:

```text
raw JSON
  └─ detect wrapper (data / backup_bundle / backup_data / tables / flat)
      └─ detect version (absent | "1.0" | "2.0")
          ├─ v1 → normalize: add defaults for new columns, mark schema_version="legacy"
          └─ v2 → validate checksum + alembic_revision
              └─ unified internal model → validate → dry-run report → restore
```

Rules:

- A v1 bundle has no checksum and no `alembic_revision`; do not reject it for that reason.
- Missing tables are restored as empty and listed in the report as `absent_in_bundle`.
- Missing columns are filled from model defaults and listed as `defaulted`.
- Unknown tables in a v1 file are ignored but reported as `ignored_unknown_table`.
- Unknown tables in a v2 file are a validation warning (or error in strict mode).
- Never write v1 again; exports always emit v2.

---

## 9. Implementation Checklist

### Phase 1 — Stop data loss (highest priority)

- [ ] Add `StaffAccountTransaction` to the backup registry/order (after `employees`, `invoices`, `users`).
- [ ] Add `ProductPrinter` (after `products` and `kitchen_printers`).
- [ ] Add `LicenseState` and `LicenseAuditLog` (decide portability policy first).
- [ ] Make wipe and sequence reset use the same registry.
- [ ] Add a test asserting registry coverage equals `Base.metadata.tables`.
- [ ] Add frontend labels for all tables (or fetch labels from the API).

### Phase 2 — Restore safety

- [ ] Serialize `Decimal` as strings; update `deserialize_val()`.
- [ ] Add `bundle_format_version`, `app_version`, `alembic_revision`, `checksum`.
- [ ] Validate bundle before restore; refuse incompatible versions.
- [ ] Accept v1 bundles (absent/`"1.0"` version) and normalize them in memory.
- [ ] Add checked-in v1 fixture bundles and a v1→current restore test.
- [ ] Enforce "new NOT NULL columns need a default/nullable" in CI.
- [ ] Return a structured restore report and show it in the UI.
- [ ] Create an automatic pre-restore backup.
- [ ] Generic unique-constraint handling derived from metadata.
- [ ] Add `POST /backup/validate` dry-run.

### Phase 3 — Export robustness

- [ ] Consistent read transaction / snapshot.
- [ ] Streaming export and `StreamingResponse` download.
- [ ] Atomic file write (`tmp` + `fsync` + `os.replace`).
- [ ] Remove duplicate `data` + `backup_bundle` payload.
- [ ] Configurable `BACKUP_DIR`; remove CWD dependency.
- [ ] Optional gzip and encryption; optional audit-log exclusion.

### Phase 4 — Operations

- [ ] Header-only auth for download (or short-lived download token).
- [ ] Retention/rotation policy and backup listing.
- [ ] Structured logs/metrics for backup success/failure.
- [ ] Document the relationship between JSON backup and `pg_dump`.
- [ ] SQLite-specific sequence handling.

---

## 10. Test Plan

| Test | Type | Assertion |
|---|---|---|
| Registry coverage | unit | `BACKUP_TABLES` == `Base.metadata.tables` (minus `alembic_version`) |
| Full round-trip | integration | Export → wipe → restore → all 48 tables match row-for-row |
| Missing-table regression | integration | `staff_account_transactions`, `product_printers`, `license_state`, `license_audit_logs` survive round-trip |
| Decimal fidelity | unit | `Decimal("0.100")` round-trips exactly |
| Unique conflicts | integration | Duplicate `invoice_number`/`username`/`ticket_number` handled deterministically |
| Sequence continuation | integration | Insert after restore does not collide (PostgreSQL and SQLite) |
| Checksum mismatch | unit | Corrupted bundle rejected before any write |
| Version mismatch | unit | Newer `alembic_revision` rejected with clear error |
| v1 bundle (`version: "1.0"`) | integration | Restores successfully into the current schema |
| v1 bundle without `version` | integration | Treated as v1 and restores |
| v1 bundle missing later tables | integration | Missing tables restored empty and reported |
| v1 bundle missing later columns | integration | Model defaults applied and reported |
| v2 reader on v1 file | integration | Normalizes in memory; no v1 rejection |
| Restore report | integration | Skipped/nullified rows are reported |
| Pre-restore backup | integration | Safety file created before wipe |
| Legacy bundle | integration | `backup_bundle`/`backup_data`/`tables` shapes still restore |
| Path traversal | integration | Existing tests in `test_audit_e2e_phases_2_to_13.py` still pass |
| Authorization | integration | Non-admin gets 403 on export/import/upload/download |

---

## Appendix A — Unique Constraints Inventory

| Table | Constraint | Handled on restore? |
|---|---|---|
| `users` | `username` | ❌ |
| `users` | `email` | ✅ nulled on duplicate/empty |
| `employees` | `phone` | ❌ |
| `membership_levels` | `name` | ❌ |
| `table_groups` | `name` | ❌ |
| `cafe_tables` | `table_number` | ❌ |
| `shelves` | `name` | ❌ |
| `shelf_positions` | `(shelf_id, level, position)` | ❌ |
| `boardgames` | `qr_code_identifier` | ❌ |
| `boardgame_personnel` | `(boardgame_id, user_id)` | ⚠️ pair dedupe |
| `customers` | `phone` | ✅ nulled on duplicate/empty |
| `checkouts` | `session_id` | ❌ |
| `recipes` | `product_id` | ❌ |
| `stock_receipts` | `receipt_number` | ❌ |
| `inventory_transactions` | `transaction_number` | ❌ |
| `inventory_transactions` | `idempotency_key` | ❌ |
| `inventory_batches` | `batch_number` | ❌ |
| `invoices` | `invoice_number` | ❌ |
| `payment_methods` | `code` | ❌ |
| `kitchen_tickets` | `ticket_number` | ❌ |
| `settings` | `key` | ✅ skipped on duplicate/empty |
| `license_state` | `installation_id` | ❌ table missing |
| `staff_account_transactions` | `idempotency_key` | ❌ table missing |
| `product_printers` | `(product_id, printer_id)` | ❌ table missing |

---

## Appendix B — Foreign-Key Special Cases

| Table | Column | Target | Handling |
|---|---|---|---|
| `cafe_tables` | `current_session_id` | `game_sessions.id` | Deferred and re-applied after sessions insert |
| `inventory_transactions` | `original_transaction_id` | `inventory_transactions.id` | Self-FK deferred |
| `inventory_batch_allocations` | `reversal_transaction_id` | `inventory_transactions.id` | Deferred if target not yet present |
| `customer_points_transactions` | `session_id` / `order_id` | `game_sessions` / `orders` | Explicit rules even if model FK metadata is missing |
| Any `*_id` pointing to `users` | — | `users.id` | If value matches an `employees.id`, remapped to its `user_id` |
| `boardgame_personnel` | `user_id` | `users.id` | If value is an employee ID, moved to `employee_id` |
| `game_sessions`, `game_session_segments`, `reservations` | table/boardgame FKs | — | Non-nullable orphan falls back to `min(target_ids)` |
| Other non-nullable FK orphans | — | — | Row skipped |
| Other nullable FK orphans | — | — | Value set to `NULL` |

---

## Appendix C — Code Reference Map

| Symbol | Location |
|---|---|
| `SAFE_BACKUP_DIR` | `backend/app/api/v1/backup.py:40` |
| `_resolve_safe_backup_path` | `backend/app/api/v1/backup.py:43` |
| `MODELS_IN_ORDER` | `backend/app/api/v1/backup.py:64` |
| `serialize_val` | `backend/app/api/v1/backup.py:111` |
| `row_to_dict` | `backend/app/api/v1/backup.py:123` |
| `deserialize_val` | `backend/app/api/v1/backup.py:133` |
| `dict_to_row` | `backend/app/api/v1/backup.py:176` |
| `dump_all_data` | `backend/app/api/v1/backup.py:183` |
| `extract_data_section` | `backend/app/api/v1/backup.py:226` |
| `_collect_fk_rules_for_table` | `backend/app/api/v1/backup.py:256` |
| `restore_all_data` | `backend/app/api/v1/backup.py:303` |
| Wipe loop | `backend/app/api/v1/backup.py:340` |
| Unique sanitization | `backend/app/api/v1/backup.py:410` |
| FK validation / self-heal | `backend/app/api/v1/backup.py:432` |
| Boardgame personnel reconstruction | `backend/app/api/v1/backup.py:540` |
| Sequence reset | `backend/app/api/v1/backup.py:684` |
| `export_backup` | `backend/app/api/v1/backup.py:753` |
| `download_backup_file` | `backend/app/api/v1/backup.py:796` |
| `import_backup` | `backend/app/api/v1/backup.py:851` |
| `upload_backup_file` | `backend/app/api/v1/backup.py:909` |
| Frontend page | `frontend/src/app/backup/page.tsx` |
| Frontend API client | `frontend/src/lib/api.ts` |
| Staff ledger model | `backend/app/models/staff_account.py` |
| License models | `backend/app/models/license.py` |
| Product-printer model | `backend/app/models/order.py` |
| Pre-update SQL backup | `update.sh`, `update.ps1` |

---

## Appendix D — Change Log

| Date | Change |
|---|---|
| 2026-12-13 | Initial audit: 44/48 table coverage, 40 identified gaps, target design, checklist, test plan |
| 2026-12-13 | Added §3.4 and §8.5: explicit backward-compatibility analysis and v1→v2 version migration policy |

---

## 11. Implementation Status (2026-12-13)

The following audit items were implemented in `backend/app/api/v1/backup.py` and related files.

### 11.1 Resolved

| ID | Item | Implementation |
|---|---|---|
| BK-01/02/03 | 4 missing tables | `staff_account_transactions`, `product_printers`, `license_state`, `license_audit_logs` added to `MODELS_IN_ORDER` (48/48 coverage) |
| BK-04/05 | Wipe + sequence reset coverage | Both now iterate the same `MODELS_IN_ORDER` registry |
| BK-06 | Decimal precision | `serialize_val()` emits `Decimal` as string; `deserialize_val()` uses SQLAlchemy type classes |
| BK-07 | Version contract | Bundle v2 with `bundle_format_version`, `app_version`, `alembic_revision`; unknown major versions rejected; v1 accepted and normalized |
| BK-08 | Integrity | SHA-256 `checksum` over canonicalized `data`; declared `counts` verified on restore |
| BK-09 | Silent data loss | Structured `restore_report` with per-table `inserted`/`skipped`/`nullified_fk`/`remapped_fk` |
| BK-10 | Unique constraints | Generic handling derived from SQLAlchemy metadata (single + composite, merge-mode preloading) |
| BK-11 | Pre-restore safety backup | Automatic `pre_restore_<timestamp>.json` written before a wiping restore |
| BK-12 | Dry-run | New `POST /api/v1/backup/validate` returns the report without writing |
| BK-15 | Atomic file write | `tmp` + `fsync` + `os.replace()` |
| BK-16 | CWD-dependent dir | `SAFE_BACKUP_DIR` resolved from `BACKUP_DIR` env or `<backend>/backups` |
| BK-20 | Fragile type detection | `isinstance` checks against `Float`/`Numeric`/`DateTime`/`Date`/`Boolean` |
| BK-24 | Timestamp consistency | UTC `...Z` via `datetime.now(timezone.utc)` |
| BK-26 | SQLite sequences | Dialect-aware branch; no-op when `sqlite_sequence` is absent |
| BK-27/BK-40 | Payload amplification | Export no longer returns `data` twice; download uses `StreamingResponse` |
| BK-28/BK-29 | Status/UI | `/status` exposes table count + registry coverage; frontend labels completed and `backup_dir` shown |
| BK-30 | Coverage test | `backend/tests/test_backup_registry_coverage.py` asserts registry == metadata |

### 11.2 Still open

- BK-13/BK-14: full streaming export and a `REPEATABLE READ` snapshot.
- BK-17: header-only download auth (query `token` still supported for direct links).
- BK-18/BK-19: bundle encryption and retention/rotation policy.
- BK-21/BK-25: strict schema-drift errors and superuser-free topological insert order.
- BK-31–BK-33/BK-39: upload size limits, streaming upload, gzip.
- BK-35: explicit merge-mode semantics.

### 11.3 License portability policy (BK-03)

Decision: the license **identity** is portable; the **anti-rollback watermark** is installation-local.

- Restored: `license_token`, `license_id`, `product_id`, `customer_id`, `customer_name`, `issued_at`, `expires_at`, `activated_at`, `activated_by`, `installation_id`.
- Reset on restore: `last_seen_utc` (to server "now"), `watermark_mac` (recomputed with the current `SECRET_KEY`), `clock_tampered = False`, `tamper_detected_at = None`, `tamper_reason = None`. The clock mirror file is rewritten to match.
- Rationale: a backup may come from another install or an older `SECRET_KEY`; carrying its watermark caused every restore to latch "clock tampered" and lock out the existing license. Resetting the watermark does not extend validity — `expires_at` is signed.
- If a bundle predates `license_state`, the current installation's license is preserved instead of wiped.
- `/api/v1/backup/import`, `/api/v1/backup/upload`, and `/api/v1/backup/validate` are license-exempt (still admin-authenticated) so a bad restore can be recovered without a new license. Export/download remain license-gated.
