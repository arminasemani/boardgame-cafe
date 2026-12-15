# Bug Report — Kitchen Receipt Resend Ignores Per-Printer Item Routing

- **Date:** 2026-12-15
- **Reported by:** user (found in production-like testing)
- **Severity:** High (operational correctness + duplicate food prep)
- **Type:** `[L]` Logical bug — resend path does not reproduce the original per-printer routing
- **Status:** ✅ FIXED (2026-12-15) — see §8

---

## 1. Symptom (as reported)

Order: `Latte + Soda + Burger`.

Original dispatch (per-item printer routing):

| Printer | Station | Items printed |
|---|---|---|
| Kitchen printer 1 | kitchen | Burger |
| Kitchen printer 2 | bar / waiter | Latte + Soda + Burger |

After a network failure and a **resend from the Audit tab**, both printers receive the **full** ticket:

| Printer | Station | Items printed on resend |
|---|---|---|
| Kitchen printer 1 | kitchen | Latte + Soda + Burger |
| Kitchen printer 2 | bar / waiter | Latte + Soda + Burger |

The kitchen therefore receives bar items, and the burger is printed twice on the kitchen station.

---

## 2. Root Cause

The resend endpoint rebuilds printer payloads from the **master snapshot only**, and the master
snapshot stores the union of all items plus the list of target printer IDs — it does **not** store
which items belong to which printer.

### 2.1 Original dispatch builds a per-printer snapshot map (correct)

`backend/app/api/v1/kitchen_tickets.py:303-323`

```python
routed_map, used_per_item = resolve_item_printers_map(
    db=db, diffs=diffs, current_items=payload.current_items,
    override_printer_ids=payload.printer_ids,
)

per_printer_snapshots: Dict[int, Dict[str, Any]] = {}
for pr_id, (pr_obj, pr_diffs) in routed_map.items():
    if not pr_diffs:
        continue
    target_printers.append(pr_obj)
    per_printer_snapshots[pr_id] = build_kitchen_receipt_snapshot(..., items=pr_diffs, ...)

master_snapshot = build_kitchen_receipt_snapshot(..., items=diffs, ...)   # union of all items
```

Routing itself comes from `resolve_item_printers_map()`
(`backend/app/services/kitchen_printer_service.py:1003-1071`): each diff is routed to the
printers assigned to its product (`Product.printer_ids` when `has_custom_printers == True`),
otherwise to all active `is_kitchen_selected` printers.

`_dispatch_snapshot_list()` (`kitchen_tickets.py:86-169`) then picks the right snapshot per printer:

```python
snap = per_printer_snapshots.get(pr.id, fallback_snapshot)
```

### 2.2 Resend throws the routing away (bug)

`backend/app/api/v1/kitchen_tickets.py:601`

```python
per_printer_snaps = {p.id: stored_snapshot for p in printers}
```

`stored_snapshot` is `ticket.snapshot_json`, i.e. the **master** snapshot whose `items` are the
union (`Latte, Soda, Burger`) — so every printer gets `fallback_snapshot`-equivalent content.
The printer *list* is still correct (it comes from `snapshot.printer_ids`), only the *content* is
wrong. That is exactly the reported symptom.

### 2.3 Why it cannot be recovered from stored data

- `build_kitchen_receipt_snapshot()` (`backend/app/services/receipt_renderer.py:103-182`) writes
  `items`, `printer_names`, `printer_ids` — **no item→printer mapping**, and items carry no
  `printer_id` field.
- `KitchenTicketDispatch` (`backend/app/models/printer.py:61-74`) stores only
  `printer_id / printer_name / status / error_message / attempt_count` — **no rendered content
  or snapshot**, so the per-printer payload of the original attempt is not persisted anywhere.
- `KitchenTicket.snapshot_json` is the only content store (`models/printer.py:50`), and it is the
  master snapshot by design.

So the current data model makes a faithful resend **impossible**; recomputing routing from
`items_json` + live `Product.printer_ids` would work but breaks the immutability guarantee
(a menu re-routing change would silently alter historical receipts), and it would also
re-introduce a second, divergent routing implementation in the resend path.

---

## 3. Reproduction

1. Create printers: `P1` (kitchen, `is_kitchen_selected=True`), `P2` (bar, `is_kitchen_selected=True`).
2. Set product routing: `Burger.has_custom_printers=True, printer_ids=[P1, P2]`;
   `Latte`/`Soda.has_custom_printers=True, printer_ids=[P2]`.
3. Dispatch an order with Latte + Soda + Burger → `P1` gets Burger, `P2` gets all three.
4. Make the network fail (or stop the printer) and resend, or simply call
   `POST /api/v1/kitchen-tickets/{id}/resend` on any per-item-routed ticket.
5. Observe: both printers receive all three items.

Minimal code-level proof: `per_printer_snaps` has the same dict value for every key, so
`per_printer_snapshots.get(pr.id, ...)` in `_dispatch_snapshot_list` always returns the master
snapshot.

---

## 4. Impact

- **Duplicate preparation:** kitchen re-cooks items it already printed (financial loss, delays).
- **Cross-station leakage:** bar items print on the kitchen station and vice-versa, defeating the
  whole point of per-item routing.
- **Duplicate paper on already-successful printers:** resend has no per-printer selectivity — it
  reprints to printers whose original dispatch succeeded (see §5.1).
- **Misleading audit trail:** the audit entry says
  `ارسال مجدد ... از اسنپ‌شات اصلی` ("resend from the original snapshot"), implying fidelity that
  does not exist (`kitchen_tickets.py:619-622`).

---

## 5. Adjacent defects found in the same code path

### 5.1 Resend is all-or-nothing, not "retry the failed printer"

`_dispatch_snapshot_list()` always iterates every supplied printer and inserts a **new**
`KitchenTicketDispatch` row with `attempt_count=1` (`kitchen_tickets.py:121-138`). Previous
dispatch rows are not inspected, so a failed `P2` retry also reprints on the already-successful
`P1`. `attempt_count` never accumulates across retries.

### 5.2 Fallback to "all kitchen printers" can leak a station-specific ticket

`kitchen_tickets.py:586-599`: if none of the snapshot's printers are still active, resend falls
back to **every** `is_active & is_kitchen_selected` printer. A ticket that only ever targeted the
bar would then print on the kitchen station too.

### 5.3 Items routed to zero printers are printed on resend

`resolve_item_printers_map()` supports products with `has_custom_printers=True` and
`printer_ids=[]` (deliberately no kitchen ticket). Those items are absent from every per-printer
snapshot but **present in the master snapshot**, so resend prints them to all printers.

### 5.4 Browser-print fallback content is also the master snapshot

`kitchen_tickets.py:625-626` joins `browser_htmls` or falls back to `ticket.rendered_html`, which
is rendered from the master snapshot — same over-printing when the browser is the printer.

### 5.5 Cancel/transfer tickets are unaffected (by design)

`dispatch_cancel_or_transfer_kitchen_receipt()`
(`kitchen_printer_service.py:1955-2153`) intentionally sends one snapshot to all kitchen printers,
so resend behaves identically there. No per-item routing is expected for those event types.

---

## 6. Recommended Fix

Persist the per-printer snapshots at dispatch time and replay them verbatim on resend.

1. **Schema:** add `per_printer_snapshots_json TEXT NULL` to `kitchen_tickets`
   (new Alembic revision after `015_normal_cafe_mode.py`), storing
   `{"<printer_id>": {snapshot...}}` — or add `snapshot_json`/`content` to
   `kitchen_ticket_dispatches` if per-attempt history is wanted.
2. **Dispatch:** in `dispatch_kitchen_ticket()`, persist the already-built
   `per_printer_snapshots` dict alongside `snapshot_json`.
3. **Resend:** replace `kitchen_tickets.py:601` with

   ```python
   stored_per_printer = json.loads(ticket.per_printer_snapshots_json or "{}")
   per_printer_snaps = {
       int(pid): snap for pid, snap in stored_per_printer.items()
   } or {p.id: stored_snapshot for p in printers}   # legacy tickets only
   ```

   and keep the existing `assigned_ids` resolution so the printer list still comes from the
   snapshot. Legacy tickets (no column value) keep today's behaviour — acceptable, they cannot be
   reconstructed.
4. **Fail closed on missing printers:** when `assigned_ids` exist but none are active, return an
   explicit error instead of falling back to all kitchen printers (§5.2).
5. **Selective retry:** pass only printers whose latest dispatch `status == "failed"` when the
   ticket status is `failed`/`partial_failed`, and increment `attempt_count` instead of inserting
   `attempt_count=1` rows (§5.1).
6. **Regression test:** in `backend/tests/` (alongside
   `test_v15_kitchen_printers_parity.py`, which currently only asserts that the route string
   exists), patch `send_kitchen_snapshot_to_printer`, dispatch a per-item-routed ticket, resend,
   and assert the snapshot passed to each printer contains only its own items.

---

## 7. Where to look (quick index)

| Concern | Location |
|---|---|
| Buggy resend line | `backend/app/api/v1/kitchen_tickets.py:601` |
| Resend endpoint | `backend/app/api/v1/kitchen_tickets.py:556-631` |
| Printer resolution on resend | `backend/app/api/v1/kitchen_tickets.py:586-599` |
| Correct per-printer dispatch | `backend/app/api/v1/kitchen_tickets.py:303-323` |
| Shared dispatch loop | `backend/app/api/v1/kitchen_tickets.py:86-169` |
| Item→printer routing | `backend/app/services/kitchen_printer_service.py:1003-1071` |
| Snapshot builder | `backend/app/services/receipt_renderer.py:103-182` |
| Ticket / dispatch models | `backend/app/models/printer.py:32-74` |
| Frontend resend button | `frontend/src/components/KitchenReceiptHistorySection.tsx:104` |
| API client | `frontend/src/lib/api.ts:1197-1200` |

---

## 8. Resolution

Implemented per §6:

- **Schema:** `kitchen_tickets.per_printer_snapshots_json TEXT NULL`
  (`backend/app/models/printer.py:51`, migration
  `backend/alembic/versions/021_kitchen_ticket_per_printer_snapshots.py`, plus the
  `init_db.py` column-patch list for non-Alembic/local installs).
- **Dispatch:** `dispatch_kitchen_ticket()` persists the per-printer snapshot map it already
  builds (`backend/app/api/v1/kitchen_tickets.py:380-383`).
- **Resend:** replays each printer's own stored snapshot and only falls back to the master
  snapshot for legacy tickets without the map (`backend/app/api/v1/kitchen_tickets.py:645-660`).
- **Fail closed:** if the ticket has assigned printers but none are active, resend returns
  `409` instead of blasting every kitchen printer (`kitchen_tickets.py:631-639`).
- **Selective retry:** when the ticket status is `failed`/`partial_failed`, only printers whose
  latest dispatch did not succeed are retried, and `attempt_count` accumulates
  (`kitchen_tickets.py:106-127`).
- **Tests:** `backend/tests/test_kitchen_resend_routing.py` (5 cases: initial routing, resend
  fidelity, failed-only retry + attempt counts, fail-closed, legacy fallback).

Verification: `pytest tests/test_kitchen_resend_routing.py tests/test_v15_kitchen_printers_parity.py`
→ 13 passed. Pre-existing failures in `test_pos_basic_html.py`,
`test_staff_accounts_multi_payment_kitchen_printers.py`, `test_business_logic.py`,
`test_pure_updates.py` were confirmed identical on a pristine `HEAD` export and are unrelated
(stale test fixtures such as `CafeTable(is_active=...)`).

**Note for existing data:** tickets created before this fix have no per-printer map and keep the
old (wrong) resend behaviour; only new dispatches are faithful.
