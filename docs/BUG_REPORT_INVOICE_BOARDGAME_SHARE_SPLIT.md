# Bug Report — Boardgame Team Share Is Mis-Split After Editing Invoice Players

- **ID:** BG-SHARE-2026-12-13
- **Date:** 2026-12-13
- **Severity:** High (systematic financial misallocation in dashboard/report payout; no data loss)
- **Area:** Invoice edit (`PUT /api/v1/invoices/{id}`) + dashboard/report share aggregation
- **Status:** Fixed in the working tree (canonical flag + migration `020` + edit reconciliation + dashboard/frontend alignment)
- **Affected files:**
  - `backend/app/api/v1/invoices.py`
  - `backend/app/models/invoice.py`
  - `backend/app/services/dashboard_service.py`
  - `backend/app/schemas/invoice.py`
  - `frontend/src/app/invoices/page.tsx`

---

## 1. Summary

The boardgame team payout is computed as:

```
boardgame_team_share = boardgame_cafe_sales × cafe_share_rate (default 15%)
                     + game_sales          × game_share_rate (default 80%)
```

An invoice is supposed to be either a **boardgame invoice** (its café sales count for the 15% share, its game fee counts for the 80% share) or a **non-boardgame invoice** (neither should count for the boardgame share).

Editing the player list does **not** reconcile the invoice's boardgame/non-boardgame state. As a result:

- Adding a player to a non-boardgame invoice creates a game fee that is paid at 80%, but the invoice's café sales stay excluded from the 15% café share.
- Removing all players from an invoice (through the legacy update fields, or on an invoice that already carries the non-boardgame marker) leaves the invoice classified as a boardgame invoice, so its café sales keep earning the 15% share even though no game is being played.

The two components of the payout are therefore calculated from **two different definitions of "boardgame invoice"**, and the edit path never updates either definition. The result is a deterministic under/over-payment of the boardgame team's share on every edited invoice.

---

## 2. The Intended Business Rule

Confirmed by the existing tests (`test_non_boardgame_invoice_and_boardgame_team_share_exclusion`, `test_boardgame_team_share_calculation`):

- Café sales on **boardgame tables** → 15% to the boardgame team.
- Café sales on **non-boardgame tables / standalone café invoices** → 0% to the boardgame team.
- Game fees → 80% to the boardgame team.
- A non-boardgame invoice must not contribute to either component.

---

## 3. Root Cause

There are five interlocking defects.

### 3.1 There is no canonical "is boardgame" state

`Invoice.is_non_boardgame` is derived from three different heuristics:

`backend/app/models/invoice.py:90`

```python
@property
def is_non_boardgame(self) -> bool:
    if self.session_id is None and float(self.game_service_fee or 0.0) <= 0.0:
        return True
    if self.notes and ("غیر بردگیم" in self.notes or "non_boardgame" in self.notes):
        return True
    return False
```

The dashboard uses a **different** predicate (`backend/app/services/dashboard_service.py:156`):

```python
non_boardgame = or_(
    Invoice.session_id.is_(None),
    Invoice.notes.like("%غیر بردگیم%"),
    Invoice.notes.like("%non_boardgame%"),
)
```

So an invoice with `session_id = NULL` and `game_service_fee > 0` is:

- **boardgame** according to the model property (unless the notes marker is present),
- **non-boardgame** according to the dashboard.

This single divergence explains most of the inconsistent behavior below.

### 3.2 `update_invoice` mutates game items but never reconciles classification

`backend/app/api/v1/invoices.py:936-1055`

When `players` is supplied:

1. The old `game_service` items are deleted and a new summary item is created (`invoices.py:999-1013`).
2. Session participants are updated **only if `invoice.session` already exists** (`invoices.py:1015`).
3. Nothing creates a `GameSession` when players are added to a session-less invoice.
4. Nothing clears `session_id`, session participants, or the `(غیر بردگیم)` note marker when the player list becomes empty.
5. `invoice.notes` is only changed if the client explicitly sends `notes`; the frontend sends `notes: undefined` when the field is empty, so the marker survives.

The totals are then recalculated from the items (`invoices.py:1184-1187`), which changes `game_service_fee` but not the invoice's boardgame identity.

### 3.3 The two payout components use different invoice sets

In `_invoice_totals` (`backend/app/services/dashboard_service.py:143-186`):

- `game_sales` sums `eff_game_fee` for **every** paid invoice, with no `non_boardgame` filter (line 168).
- `non_boardgame_cafe_sales` filters by the `non_boardgame` predicate (line 174).
- `boardgame_cafe_sales = today_cafe_sales - non_boardgame_cafe_sales` (line 318).

Therefore a session-less invoice with a game fee contributes to the 80% game share while its café sales are excluded from the 15% café share. A session-linked invoice with no game fee still contributes its café sales to the 15% share.

### 3.4 The legacy update branches bypass the delete-all guard

The `players: []` path has a guard (`invoices.py:943`):

```python
if len(inv_in.players) == 0 and not invoice.is_non_boardgame:
    raise HTTPException(status_code=400, detail="حداقل یک بازیکن باید تعریف شده باشد")
```

But the legacy branch (`invoices.py:1057-1175`) accepts `game_service_items: []` or `player_numbers: 0` and deletes every game-service item **without any guard**. It also skips the session update because `player_count == 0`, leaving the session and its participants untouched.

### 3.5 The frontend mirrors the same split and uses the stale property as a guard

`frontend/src/app/invoices/page.tsx:1139-1143`

```ts
if (!editInvoice.is_non_boardgame && editPlayers.length === 0) {
  showToast('حداقل یک بازیکن باید برای محاسبه ورودی بردگیم تعریف شده باشد', 'error');
  return false;
}
```

`frontend/src/app/invoices/page.tsx:1439-1449`

```ts
const totalFilteredBoardgameCafeFees = validInvoices
  .filter((inv) => !inv.is_non_boardgame && inv.session_id)
  .reduce((sum, inv) => sum + (inv.orders_fee || 0), 0);
const totalFilteredNonBoardgameCafeFees = validInvoices
  .filter((inv) => inv.is_non_boardgame || !inv.session_id)
  .reduce((sum, inv) => sum + (inv.orders_fee || 0), 0);
const boardgameTeamShare = Math.round(
  (totalFilteredBoardgameCafeFees * cafeShareRate) +
  (totalFilteredGameFees * gameShareRate)
);
```

The page's own summary uses the same mismatched predicates as the backend, and `totalFilteredGameFees` includes game fees from non-boardgame invoices.

---

## 4. Reproduction

Environment: in-process `starlette.testclient.TestClient`, SQLite fixture, `LICENSE_ENFORCEMENT_ENABLED=false`, default share rates (15% café / 80% game). Admin user.

### Scenario A — Add a player to a non-boardgame invoice (confirmed via the normal API/GUI payload)

1. Create a non-boardgame manual invoice with one café item (100,000):

```http
POST /api/v1/invoices/manual
{"is_non_boardgame": true, "payment_status": "paid", "status": "PAID",
 "cafe_items": [{"product_id": 1, "quantity": 1, "unit_price": 100000}]}
```

Observed:

```
session_id = None
is_non_boardgame = true
game_service_fee = 0
orders_fee = 100000
notes = "... (غیر بردگیم)"
dashboard: cafe=200000, game=0, non_bg_cafe=200000, team_share=0
```

> The 200,000 figure is a separate pre-existing quirk: `create_manual_invoice`
> also creates a historical `Order` with `session_id = NULL` / `table_id = NULL`,
> and `_standalone_orders_total` counts it in addition to the invoice. It inflates
> both `today_cafe_sales` and `non_boardgame_cafe_sales` by the same amount, so it
> does **not** change the share delta below, but it makes the café totals look
> double-counted.

2. Edit the invoice and add one player (60 min × 80,000):

```http
PUT /api/v1/invoices/{id}
{"players": [{"name": "P1", "membershipStatus": "non_member",
              "duration": 60, "durationUnit": "minutes",
              "hourlyRate": 80000, "discountType": "percent", "discount": 0}]}
```

Observed:

```
session_id = None              # still no session
is_non_boardgame = true        # marker still present
game_service_fee = 80000
orders_fee = 100000
dashboard: cafe=200000, game=80000, non_bg_cafe=200000, team_share=64000
```

Expected if the invoice is now a boardgame invoice:

```
15% × 100,000 + 80% × 80,000 = 15,000 + 64,000 = 79,000
```

Actual: **64,000** → the café portion (15,000) is silently dropped. The game portion is paid even though the invoice is still classified as non-boardgame.

### Scenario B — Remove all players from a boardgame invoice

The React GUI blocks `players: []` for a genuine boardgame invoice (backend returns `400 حداقل یک بازیکن باید تعریف شده باشد`), so the GUI "delete all players" path in the current build only proceeds when `is_non_boardgame` is already true (for example, the invoice produced by Scenario A, or an invoice whose notes contain the marker).

However, the legacy fields bypass the guard completely. Starting from a boardgame invoice with one player (80,000) and one café item (100,000):

```http
PUT /api/v1/invoices/{id}
{"game_service_items": []}
```

Observed:

```
HTTP 200
session_id = 1                 # session link retained
is_non_boardgame = false       # still classified as boardgame
game_service_fee = 0
orders_fee = 100000
dashboard: cafe=100000, game=0, non_bg_cafe=0, team_share=15000
```

Expected if the invoice is now non-boardgame: **0**. Actual: **15,000** paid on café sales for a table with no game activity.

The same result is produced by `{"player_numbers": 0}`.

Additional data-integrity side effect: the session and its participants are left behind. `GET /api/v1/invoices/{id}` still reports the deleted player, and the session still has `number_of_players = 1`, `participants = 1`, `status = completed`. The `Invoice.players` property (`models/invoice.py:157`) falls back to session participants, so the invoice continues to display a player that no longer has a game-service item.

### Scenario C — Clearing the note marker makes the GUI and dashboard disagree

Starting from Scenario A, send `notes: ""` in the same update. The `(غیر بردگیم)` marker disappears:

```
session_id = None
is_non_boardgame = false       # GUI now treats it as a boardgame invoice
game_service_fee = 80000
dashboard: non_bg_cafe = 200000, team_share = 64000
```

The GUI and the dashboard now disagree about the same invoice: the GUI would block deleting all players, while the dashboard still excludes the café sales. This is the direct consequence of §3.1.

---

## 5. Financial Impact

With default rates (15% café / 80% game):

| Edit | Invoice state | Correct share | Actual share | Error |
|---|---|---|---|---|
| Non-boardgame 100k café + add 80k player | session NULL, marker kept | 79,000 | 64,000 | **−15,000 (underpaid)** |
| Boardgame 100k café + remove all players | session kept, no marker | 0 | 15,000 | **+15,000 (overpaid)** |
| Non-boardgame 100k café + add 80k extra game service | session NULL, marker kept | 79,000 | 64,000 | **−15,000 (underpaid)** |

The error is proportional to the invoice's café sales (15%) or game fee (80%), so it scales with volume. Every edited invoice drifts the team payout, and the dashboard, the invoices-page summary, and the printed/analytical reports will not agree with each other.

---

## 6. Blast Radius

| Surface | Effect |
|---|---|
| Dashboard `boardgame_team_share` | Wrong payout (under/over) |
| Invoices page summary (`boardgameTeamShare`) | Same wrong number, independently recomputed |
| `today_game_sales` | Includes game fees from invoices the dashboard calls non-boardgame |
| `today_non_boardgame_cafe_sales` | Uses `session_id`/notes instead of the invoice's actual state |
| Invoice detail / print | Scenario B still shows ghost players from session participants |
| Boardgame analytics | Scenario A creates game revenue with no `GameSession`/segment, so the boardgame is never credited with a play |
| Visitor counts | Scenario A summary game item has no `participant_id`, so the added player is not counted as a visitor |
| Session/table state | Scenario B leaves a completed session with participants after all players are "deleted" |

---

## 7. Recommended Fix

### 7.1 Introduce one canonical flag (root fix)

Add a real column, e.g. `invoices.is_non_boardgame BOOLEAN NOT NULL DEFAULT FALSE`, set at creation and updated on every edit. Stop deriving classification from `session_id`, `game_service_fee`, and free-text notes.

- Backfill: `is_non_boardgame = (session_id IS NULL AND game_service_fee <= 0) OR notes LIKE '%غیر بردگیم%' OR notes LIKE '%non_boardgame%'`.
- Replace `Invoice.is_non_boardgame` property, the dashboard predicate, and the frontend filters with this column.
- Keep the notes marker only as display text, never as logic.

### 7.2 Reconcile classification inside `update_invoice`

When `players` (or `extra_game_services`) changes:

- If the resulting game fee is `> 0` and the invoice has no session, either create a `GameSession` (mirroring `create_manual_invoice`) or set `is_non_boardgame = False` and ensure the dashboard uses the flag, not `session_id`.
- If the resulting player count is `0`, set `is_non_boardgame = True`, detach/close the session (`session_id = NULL` or mark it cancelled), remove session participants, and remove the session from boardgame/table analytics.
- Remove or add the `(غیر بردگیم)` note marker in the same transaction so the UI label matches the flag.

### 7.3 Align the two payout components

In `_invoice_totals`, apply the **same** `non_boardgame` predicate to `game_sales` as to `non_boardgame_cafe_sales`:

```python
func.coalesce(func.sum(case((~non_boardgame, eff_game_fee), else_=0.0)), 0.0)
```

and mirror that in the frontend summary (`totalFilteredGameFees` should exclude non-boardgame invoices).

### 7.4 Guard the legacy branches

Apply the same "cannot delete all players unless the invoice is non-boardgame" rule to `player_numbers`, `game_service_items`, and `extra_game_services`, and run the same session/participant cleanup as the `players` path. Better: deprecate the legacy fields and reject them with `410`/`400` once the frontend no longer sends them.

### 7.5 Make conversion explicit in the UI

Add an explicit "Convert to non-boardgame" / "Convert to boardgame" action that calls the backend flag, instead of relying on "delete all players" as an implicit conversion. When the last player is deleted from a boardgame invoice, show a confirmation that explains the café-share consequence.

### 7.6 Add regression tests

Suggested tests (extend `backend/tests/test_business_logic.py` or the e2e suite):

1. `test_add_player_to_non_boardgame_invoice_updates_share_classification`
   - Create non-boardgame invoice with 100k café.
   - Add one 80k player.
   - Assert `is_non_boardgame == False`, `session_id` is set (or the canonical flag is false), and `boardgame_team_share == 79000`.
2. `test_remove_all_players_from_boardgame_invoice_excludes_cafe_share`
   - Create boardgame invoice with 100k café + 80k player.
   - Remove all players through `players: []` **and** through `game_service_items: []`.
   - Assert `is_non_boardgame == True`, `boardgame_team_share == 0`, session participants are gone, and `GET /invoices/{id}.players == []`.
3. `test_legacy_player_fields_cannot_bypass_delete_all_guard`
   - Assert `player_numbers: 0` / `game_service_items: []` on a boardgame invoice either returns 400 or performs full cleanup.
4. `test_dashboard_and_frontend_share_predicates_match`
   - Assert the backend `boardgame_team_share` equals the frontend formula for the same fixture set.

---

## 8. Evidence / Commands Used

- Code tracing: `backend/app/api/v1/invoices.py:936-1187`, `backend/app/models/invoice.py:90-180`, `backend/app/services/dashboard_service.py:143-332`, `frontend/src/app/invoices/page.tsx:1139-1449`.
- Reproduction: in-process `TestClient` against a throwaway SQLite DB (`/tmp/bg_repro*.db`), with `LICENSE_ENFORCEMENT_ENABLED=false` and default share rates.
- Observed outputs are quoted verbatim in §4.

The investigation itself made no source changes; the implemented fix is summarized below.

---

## 9. Implementation Summary (Fix Applied)

The fix follows §7.1–§7.4:

- Added the persisted `invoices.is_non_boardgame` column and removed the
  derived property (`backend/app/models/invoice.py`).
- Added Alembic migration `020_invoice_non_boardgame_flag` and an `init_db.py`
  backfill for legacy/packaged databases.
- Set the flag at every invoice-creation site: manual invoices, non-boardgame
  table settlements, standalone order invoices, and session settlements.
- `PUT /api/v1/invoices/{id}` now recomputes the flag from the actual invoice
  items after every edit, so adding/removing players (or using the legacy
  `player_numbers` / `game_service_items` fields) always updates classification.
- The dashboard now filters **both** café share and game share by the same
  persisted flag, and visitor counts ignore non-boardgame invoices' sessions.
- The invoices page summary uses the same flag and excludes non-boardgame game
  fees; deleting the last player now asks for confirmation instead of being
  blocked.
- Regression tests: `backend/tests/test_invoice_boardgame_share_split.py`.
