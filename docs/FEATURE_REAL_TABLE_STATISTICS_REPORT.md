# Real-Table Statistics Feature — Analysis & Implementation Report

## 1. Executive summary

The application currently treats every row in `cafe_tables` as a physical table.
That is why a tab/group used for personnel, events, or bookkeeping still inflates
the dashboard and table reports.

The clean fix is to persist a physical/logical flag and make **only statistics
and table-report queries** respect it:

- Add `cafe_tables.is_real` (boolean, default `true`).
- Keep every operational screen unchanged: table grid, POS, orders, reservations,
  invoices, transfers, sessions, checkout, etc. still show all entries.
- Filter the flag only in dashboard table KPIs, table-report utilization/rows,
  and the table-report Excel export.
- Do not change revenue, invoice, visitor, session, or financial-report logic.

Recommended storage level: **per table** (`CafeTable.is_real`), because the
statistic counts individual tables and group membership is mutable. The UI can
still present the feature as a tag on each table card plus a bulk toggle inside
the tab manager, which matches the requested “واقعی” workflow.

---

## 2. Current architecture

### 2.1 Data model

`backend/app/models/table.py`

- `TableGroup` (`table_groups`) is the “بخش / تب میز” container.
- `CafeTable` (`cafe_tables`) is the countable table row.
- `CafeTable.group_id` is nullable; deleting a group sets `group_id = NULL`
  (`backend/app/api/v1/table_groups.py:173-188`).
- There is no field that distinguishes a physical table from a logical entry.

Relevant model lines:

- `backend/app/models/table.py:6-15` — `TableGroup`
- `backend/app/models/table.py:18-38` — `CafeTable`
- `backend/app/models/table.py:40-44` — `display_name`

### 2.2 Where table counts are produced

| Consumer | File / lines | Current behavior |
|---|---|---|
| Dashboard table KPIs | `backend/app/services/dashboard_service.py:105-116` | Counts all rows, all `Occupied`, all `Available`, all `Non-boardgame` |
| Dashboard cache fingerprint | `backend/app/services/dashboard_service.py:89-102` | Uses `COUNT(cafe_tables.id)` so a flag change would not invalidate cache |
| Dashboard payload | `backend/app/services/dashboard_service.py:307`, `344-361` | Maps the four counts into `DashboardStats` |
| Table report | `backend/app/api/v1/reports.py:391-408` | `total_tables = db.query(CafeTable).count()`, active count, utilization, and all rows |
| Table report Excel | `backend/app/api/v1/reports.py:471-480`, `529` | Loads all tables and builds one row per table |
| Excel renderer | `backend/app/services/excel_export_service.py:543-700` | Renders whatever rows the endpoint passes |
| Tab counts (UI only) | `backend/app/api/v1/table_groups.py:23`, `88`, `108`, `142` | Counts all tables in each group; not a statistic |
| Dashboard KPI cards | `frontend/src/app/page.tsx:304-306` | Displays `active_tables_count`, `available_tables_count`, `total_tables_count` |
| Dashboard header/tab counts | `frontend/src/app/page.tsx:447`, `490`, `502`, `547` | Uses `tables.length` from `/tables/summary`; operational count |
| Table report UI | `frontend/src/app/reports/page.tsx:778-850` | Displays utilization and `sessions_per_table` rows |

### 2.3 What is not affected

These must remain unchanged unless the product owner explicitly expands scope:

- Revenue, cafe sales, game sales, boardgame-team share.
- Invoice counts, visitor counts, active session counts.
- Financial reports, cafe-item reports, boardgame reports.
- POS, orders, reservations, invoices, transfers, checkout, table maintenance.
- Table management screens and tab/group counts.

The request says “nothing more”, so the implementation should be a narrow filter
on table-count statistics, not a global visibility rule.

---

## 3. Root cause

There is no persisted notion of “physical table”. Every aggregate starts from
`CafeTable` without a predicate, so logical entries are indistinguishable from
real ones.

The fix is therefore not a UI-only filter. The backend must own the flag and
apply it at the query layer, otherwise direct API consumers and exports will
continue to show wrong numbers.

---

## 4. Feature semantics

Define the flag as:

- `is_real = true`: a physical table in the cafe. Included in occupancy,
  availability, total-table, utilization, and per-table report statistics.
- `is_real = false`: a logical entry used for personnel, events, bookkeeping,
  or any non-physical purpose. Still fully usable in operations, but excluded
  from table statistics.

Backward compatibility:

- Existing rows must default to `true`.
- Old clients that create tables without the field must get `true`.
- Old backups that do not contain the field must restore as `true`.

---

## 5. Design options

### Option A — `CafeTable.is_real` (recommended)

Add the boolean to the counted unit.

Pros:

- Matches the statistic: the statistic counts tables, so the flag lives on a table.
- Survives moving a table between tabs without silently changing statistics.
- Survives deleting a tab: unassigned tables keep their own flag.
- Simple SQL: one predicate, no joins.
- Simple cache fingerprint: count real tables.
- Easy per-table badge and edit checkbox.

Cons:

- If a whole tab is non-real, the user must mark each table, unless a bulk action
  is added.

Mitigation:

- Add a bulk “mark all tables in this tab as real/non-real” action in the tab
  manager. This gives the requested tab-level workflow while keeping the source
  of truth at the table level.

### Option B — `TableGroup.is_real`

Add the boolean to the tab/group.

Pros:

- Exactly matches the wording “tag on table tabs”.
- One toggle covers every table in the tab.

Cons:

- Statistics need an outer join:
  `group_id IS NULL OR table_groups.is_real = true`.
- Deleting a non-real group sets its tables to `group_id = NULL`, which would
  make them real again unless extra logic is added.
- Moving a table into a real tab silently changes statistics.
- A real table cannot live inside an otherwise non-real tab.
- Cache invalidation must also watch group changes.

### Option C — hybrid (group default + table override)

Add both `TableGroup.is_real` and `CafeTable.is_real` (nullable override).

Pros: maximum flexibility.

Cons: two sources of truth, more UI, more tests, more migration complexity.
Not recommended for a “nothing more” feature.

### Decision

Use **Option A**. If the product owner insists that the flag belongs to the tab
itself, use Option B, but document the move/delete caveats and add explicit
handling when a group is deleted.

---

## 6. Implementation plan

### 6.1 Database

1. Add the column to the model:

   `backend/app/models/table.py`

   ```python
   from sqlalchemy import Boolean, true

   is_real = Column(
       Boolean,
       default=True,
       nullable=False,
       server_default=true(),
   )
   ```

   Use `server_default` so existing databases get `true` during the `ALTER TABLE`.

2. Add a new Alembic revision after the current head
   `021_kitchen_ticket_per_printer_snapshots`:

   `backend/alembic/versions/022_cafe_tables_is_real.py`

   ```python
   revision = "022_cafe_tables_is_real"
   down_revision = "021_kitchen_ticket_per_printer_snapshots"
   ```

   Upgrade:

   - Inspect `cafe_tables`.
   - If `is_real` is missing, add it as `BOOLEAN NOT NULL DEFAULT TRUE`
     (`1` on SQLite).
   - Optionally run `UPDATE cafe_tables SET is_real = TRUE WHERE is_real IS NULL`
     for safety.

   Downgrade: drop the column if present.

3. Add the column to the non-Alembic bootstrap patch list:

   `backend/init_db.py:38-75`

   ```python
   ("cafe_tables", "is_real", "BOOLEAN NOT NULL DEFAULT TRUE", "BOOLEAN NOT NULL DEFAULT 1"),
   ```

   This is required for packaged/local databases created by `create_all` and
   patched by `ensure_schema_columns`.

4. No index is required. The table count is small and the predicate is not
   selective enough to justify one.

### 6.2 Schemas

`backend/app/schemas/table.py`

- Add `is_real: bool = True` to `TableBase` (`:33-40`).
- Add `is_real: Optional[bool] = None` to `TableUpdate` (`:45-52`).
- `TableOut` inherits it from `TableBase` (`:54-61`).
- `TableVisualOut` inherits it from `TableOut` (`:93-112`).
- Add `is_real: bool = True` explicitly to `TableSummaryOut` (`:129-157`),
  because it does not inherit `TableBase`.

Important: `TableVisualOut` and `TableSummaryOut` are constructed manually in
`backend/app/api/v1/tables.py`. If the field is not passed there, Pydantic will
use the default `true` and the UI will mislabel non-real tables:

- `TableVisualOut(...)` at `backend/app/api/v1/tables.py:250-267`
- `TableSummaryOut(...)` at `backend/app/api/v1/tables.py:556-570`

Add `is_real=t.is_real` to both constructors.

### 6.3 API

`backend/app/api/v1/tables.py`

- `create_table` (`:888-918`) constructs `CafeTable` explicitly. Add:

  ```python
  is_real=table_in.is_real,
  ```

- `update_table` (`:959-990`) already uses
  `table_in.dict(exclude_unset=True)` and `setattr`, so `is_real` works
  automatically once it is in `TableUpdate`.
- Include the flag in audit details if desired:
  `details=f"افزودن میز شماره {t.table_number} (واقعی={t.is_real})"`.

`backend/app/api/v1/table_groups.py`

- No change required for Option A.
- If the tab manager needs a real count from the API, add
  `real_tables_count` to `TableGroupOut` and compute it in the four list/detail
  responses. The frontend can also compute it from the already-loaded table
  list, so this is optional.

`backend/app/api/v1/pos_html.py`

- No change required for statistics.
- If POS should display a “غیرواقعی” badge, add `is_real` to the manual
  `tables_out` dict around `:336-355`. Otherwise leave it untouched.

### 6.4 Statistics queries

#### Dashboard

`backend/app/services/dashboard_service.py`

`_table_counts` (`:105-116`):

```python
select(
    func.count(CafeTable.id),
    ...
).where(CafeTable.is_real.is_(True))
```

`_fingerprint` (`:89-102`):

Add a real-table count so toggling the flag invalidates the 5-second cache:

```python
select(func.count(CafeTable.id)).where(CafeTable.is_real.is_(True)).scalar_subquery(),
```

Keep or replace the existing `COUNT(cafe_tables.id)`; either way the real count
must be part of the fingerprint.

No change is needed in `compute_dashboard_stats` assignment (`:307`, `344-361`)
beyond the filtered `_table_counts`.

#### Table report

`backend/app/api/v1/reports.py`

`get_table_reports` (`:391-408`):

```python
real_tables_q = db.query(CafeTable).filter(CafeTable.is_real.is_(True))
total_tables = real_tables_q.count() or 1
...
active_tables = real_tables_q.filter(...).count()
...
tables = real_tables_q.order_by(CafeTable.table_number).all()
```

`export_tables_report_excel` (`:471-480`, `529`):

```python
tables = (
    db.query(CafeTable)
    .filter(CafeTable.is_real.is_(True))
    .order_by(CafeTable.table_number)
    .all()
)
```

This removes non-real tables from:

- utilization denominator,
- utilization numerator,
- `sessions_per_table` rows,
- Excel summary rows,
- Excel detailed-session rows.

#### Average session duration

In boardgame mode, `average_session_duration_minutes` is computed from
`valid_sessions` (`:452-457`), not from the filtered `tables` list. If the goal
is a fully real-only table report, filter `valid_sessions` to sessions associated
with real tables before computing the average:

```python
real_ids = {t.id for t in tables}
valid_sessions = [
    s for s in valid_sessions
    if s.table_id in real_ids
    or any(inv.table_id in real_ids for inv in s.invoices if ...)
]
```

If the product owner only wants the **count** fixed, leave the average as-is.
Recommendation: filter it for consistency, because otherwise the report can
show “real tables only” rows but an average polluted by non-real sessions.

#### Active sessions KPI

`active_game_sessions_count` comes from `GameSession` (`dashboard_service.py:119-130`),
not from `CafeTable`. A non-real table with an active event session will still
increment this KPI. The request targets table counts, so leave it unchanged
unless the owner wants “real-only sessions” too. Flag this as a decision point.

### 6.5 Frontend

`frontend/src/types/index.ts`

- Add `is_real?: boolean` to `CafeTable` (`:217-230`).
- Add `is_real?: boolean` to `TableGroup` only if Option B is chosen.
- `DashboardStats` does not need a new field; its existing table counts become
  real-only automatically.

`frontend/src/app/tables/page.tsx`

- Add state:

  ```tsx
  const [newIsReal, setNewIsReal] = useState(true);
  const [editIsReal, setEditIsReal] = useState(true);
  ```

- Include it in create/update payloads (`:254-266`, `:291-303`):

  ```tsx
  is_real: newIsReal,
  is_real: editIsReal,
  ```

- Add a checkbox to the add modal (`:949-1043`) and edit modal (`:1045-1130`):

  ```tsx
  <label className="flex items-center gap-2 text-xs font-bold text-slate-700">
    <input
      type="checkbox"
      checked={newIsReal}
      onChange={(e) => setNewIsReal(e.target.checked)}
    />
    میز واقعی در سالن
  </label>
  ```

- Add a badge on the table card near the group badge (`:560-586`):

  ```tsx
  {!t.is_real && (
    <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200">
      غیرواقعی
    </span>
  )}
  ```

- In the tab manager (`:1542-1598`), add a bulk action per tab:

  - “همه میزهای این تب واقعی”
  - “همه میزهای این تب غیرواقعی”

  This calls `api.tables.update(tableId, { is_real: false })` for each table in
  the group. It gives the user the requested tab-level workflow without changing
  the storage model.

- Do not filter `filteredTables` (`:385-390`) or the group tab counts. Operational
  screens must still show all entries.

`frontend/src/app/page.tsx`

- KPI cards (`:304-306`) need no change; they read the filtered backend stats.
- The header/tab counts (`:447`, `490`, `502`, `547`) use `tables.length` and
  will still include non-real entries. If the owner wants these to match the
  KPI, change them to `tables.filter((t) => t.is_real !== false).length`.
  Recommendation: leave them as operational counts and label them “همه میزها”,
  or add a separate “میزهای واقعی” count.

`frontend/src/app/reports/page.tsx`

- No structural change required; the endpoint returns filtered rows.
- Optional: change the subtitle at `:811-815` to mention “فقط میزهای واقعی”.

### 6.6 Backup and restore

`backend/app/api/v1/backup.py`

- Export uses `row_to_dict` (`:176-177`), which serializes every model column.
  The new column is exported automatically.
- Restore uses `dict_to_row` (`:235-240`), which only sets columns present in
  the backup. Old bundles without `is_real` will fall back to the model default
  `true` on insert.
- No registry change is required; `cafe_tables` is already registered
  (`:92-93`).

Add a regression test that restores a bundle without `is_real` and asserts the
restored table is real.

### 6.7 Documentation

- Add the feature to `README.md` near the table/tab feature list (`:57-61`).
- Add a short note to `docs/FINANCIAL_FIELDS.md` only if the flag affects any
  financial field; it does not, so this is optional.
- Update `GUI_INVENTORY.md` only if the GUI inventory is maintained for every
  modal field.

---

## 7. Exact change list

| File | Change |
|---|---|
| `backend/app/models/table.py` | Add `CafeTable.is_real` boolean, default `true` |
| `backend/alembic/versions/022_cafe_tables_is_real.py` | New migration adding/backfilling the column |
| `backend/init_db.py` | Add the column to `_ADDED_COLUMNS` |
| `backend/app/schemas/table.py` | Add `is_real` to `TableBase`, `TableUpdate`, `TableSummaryOut` |
| `backend/app/api/v1/tables.py` | Pass `is_real` in create and in both manual response constructors |
| `backend/app/services/dashboard_service.py` | Filter `_table_counts`; add real count to `_fingerprint` |
| `backend/app/api/v1/reports.py` | Filter total/active/rows in report and Excel export; optionally filter session average |
| `frontend/src/types/index.ts` | Add `is_real?: boolean` to `CafeTable` |
| `frontend/src/app/tables/page.tsx` | Add checkbox, payload fields, card badge, bulk tab action |
| `frontend/src/app/page.tsx` | Optional: real-only header counts or label clarification |
| `frontend/src/app/reports/page.tsx` | Optional: subtitle clarification |
| `backend/tests/...` | Add dashboard/report/export/backup regression tests |

---

## 8. Edge cases and risks

1. **Dashboard cache staleness.** The dashboard cache key/fingerprint currently
   counts all tables. If the flag is toggled and the fingerprint does not change,
   the dashboard can show old numbers for up to the cache TTL. Add a real-table
   count to `_fingerprint`.

2. **Manual response constructors.** `TableVisualOut` and `TableSummaryOut` are
   built by hand. A schema default of `true` will silently mislabel non-real
   tables unless `is_real=t.is_real` is passed.

3. **Group-level deletion.** If Option B is chosen, deleting a non-real group
   currently sets `group_id = NULL` (`table_groups.py:173-188`), which would make
   its tables real by default. Option A avoids this entirely.

4. **Moving tables between tabs.** With Option A, moving a table does not change
   its real/non-real status. With Option B, it does. Decide which behavior is
   expected.

5. **Non-real occupied tables.** A non-real table can still be `Occupied` and can
   have an active session. Dashboard `active_tables_count` will exclude it, but
   `active_game_sessions_count` will still include its session. This is consistent
   with “only table counts change”, but it can look odd. Confirm with the owner.

6. **Report average duration.** If only the row list is filtered, the average
   session duration can still include non-real sessions. Filter sessions too if
   the report is meant to be fully real-only.

7. **Old backups.** A backup created before the migration has no `is_real` key.
   `dict_to_row` will omit it and the model default `true` applies. Add a test.

8. **Old API clients.** `TableCreate` defaults `is_real` to `true`, so clients
   that do not send the field keep the current behavior.

9. **Table number uniqueness.** Non-real tables still consume `table_number`
   values. This is unchanged and probably desired for operational references.

10. **Audit trail.** Include the real/non-real state in create/update audit
    details so a later investigation can explain why a statistic changed.

11. **No index.** The table count is small and the flag is low-cardinality. An
    index is unnecessary and would add write overhead.

12. **Concurrency.** Toggling the flag while the dashboard polls is safe; the
    worst case is one stale cached response until the fingerprint/TTL refreshes.

13. **Explicit null in `TableUpdate`.** If `is_real` is declared as
    `Optional[bool]`, a client can send `null`. The column is `NOT NULL`, so
    either reject `null` in the schema or skip `None` before `setattr` in
    `update_table`.

---

## 9. Test plan

### Backend integration tests

Add tests near the existing dashboard/report tests
(`backend/tests/test_audit_e2e_phases_2_to_13.py`,
`backend/tests/test_v17_normal_cafe_mode.py`,
`backend/tests/test_invoice_boardgame_share_split.py`).

Cases:

1. Create 3 real tables and 2 non-real tables.
2. `GET /api/v1/reports/dashboard`:
   - `total_tables_count == 3`
   - `available_tables_count == 3` when all real tables are `Available`
   - `active_tables_count == 0`
3. Occupy one real table and one non-real table:
   - `active_tables_count == 1`
   - `available_tables_count == 2`
4. `GET /api/v1/reports/tables`:
   - `overall_utilization_percentage` uses only real tables
   - `sessions_per_table` has no non-real table rows
5. `GET /api/v1/reports/tables/export/excel`:
   - Excel row count excludes non-real tables
6. Toggle a table from real to non-real:
   - dashboard count changes
   - cache does not serve the old value beyond the expected TTL
7. Restore an old backup without `is_real`:
   - restored table has `is_real == true`
8. Normal cafe mode:
   - `non_boardgame_tables_count` excludes non-real tables
   - `active_tables_count` in normal mode excludes non-real tables

### Manual QA

1. Create a tab named “پرسنل” and a table inside it.
2. Mark the table as non-real.
3. Confirm it still appears in:
   - table management grid
   - POS
   - orders
   - reservations
   - invoices
4. Confirm it disappears from:
   - dashboard “میزهای در حال بازی” and “میزهای خالی و آماده”
   - dashboard total-table denominator
   - reports “درصد اشغال لحظه‌ای سالن”
   - reports table rows
   - Excel export
5. Toggle it back to real and confirm all statistics return.

### Commands

```bash
cd backend
python -m pytest tests/test_audit_e2e_phases_2_to_13.py -q
python -m pytest tests/test_v17_normal_cafe_mode.py -q
python -m pytest tests/test_backup_registry_coverage.py -q
```

Frontend:

```bash
cd frontend
npm run build
```

---

## 10. Rollout and rollback

Rollout:

1. Deploy the migration and backend.
2. All existing tables become `is_real = true`, so no statistic changes on day one.
3. Users tag personnel/event tables as non-real.
4. Statistics immediately exclude them on the next dashboard refresh.

Rollback:

1. Revert the frontend/backend code.
2. Downgrade the migration to drop `is_real`.
3. No operational data is lost; non-real tables remain ordinary tables again.

---

## 11. Effort estimate

| Area | Estimate |
|---|---|
| Model + migration + bootstrap patch | 1–2 hours |
| Backend schemas/API/statistics filters | 2–3 hours |
| Frontend checkbox/badge/bulk action | 2–4 hours |
| Tests | 2–3 hours |
| Documentation | 0.5 hour |
| **Total** | **~1 developer day** |

Option B (group-level) is slightly less frontend work but more backend/query and
edge-case work; the total is similar.

---

## 12. Open questions for the product owner

1. Is “real” a property of a **table** or of an entire **tab**? The wording says
   tab, but the statistic counts tables. Recommendation: table-level storage with
   a tab-level bulk toggle.
2. Should non-real tables appear in the table report with a “غیرواقعی” badge, or
   be hidden entirely? Recommendation: hide from aggregate rows, or show them in
   a separate “غیرواقعی” section if visibility is needed.
3. Should `active_game_sessions_count` also exclude sessions on non-real tables?
   Recommendation: no for this feature, because the request is specifically about
   table counts.
4. Should the dashboard header “تعداد کل میزها” and tab counts show all entries
   or only real ones? Recommendation: keep them as operational counts and label
   them clearly, or add a separate real-only count.
5. Should a non-real table be allowed to be `Occupied` and start sessions? Current
   behavior allows it; the feature only changes statistics, so keep it allowed.

