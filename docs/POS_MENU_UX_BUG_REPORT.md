# POS Basic HTML — Menu Scroll & Add-Item Feedback Bug Report

- **Date:** 2026-12-15
- **Area:** Basic HTML POS (`/pos`)
- **Primary file:** `backend/app/api/v1/pos_html.py`
- **Status:** Fixed in this change set
- **Severity:** Medium UX defect (high friction on every order-entry flow; no data loss or security impact)

---

## 1. Executive Summary

The basic HTML POS renders the whole table-detail view as one long page. The
menu is a normal card inside that page, and every menu interaction rebuilds the
entire `detailContent` DOM:

- tapping a category calls `renderTableDetail()`;
- typing in the search box calls `renderTableDetail()` on every keystroke;
- tapping a product calls `renderTableDetail()`.

Because the menu has no independent scroll area, its height changes when the
category filter changes. The page therefore grows or shrinks under the user's
finger, and the item they wanted can move below the viewport. The only
confirmation that an item was added is a message at the very top of the page
(`#msgBar`) and a draft card further down the page, so the user often has to
scroll to verify the tap.

The fix turns the menu into a fixed-height, independently scrollable pane with
always-visible category chips, adds a fixed bottom draft bar with live count,
total and send action, and replaces full-page re-renders with partial menu /
draft / committed-item updates.

---

## 2. User-Visible Symptoms

1. **Page height jumps when a category is selected.**
   The category grid is replaced by an item grid of a different height. The
   menu card and everything below it move.

2. **Items can disappear below the fold after a category tap.**
   The old UI inserted a "back to categories" row above the item grid. On a
   phone, that row plus the existing search/quantity/note fields can push the
   first item row below the visible area.

3. **The user must scroll to confirm an item was added.**
   `addDraftItem()` shows `showMsg(...)` in `#msgBar`, which sits at the top of
   `.container`. The draft card is rendered below the menu and above the
   committed-items card. Neither is near the tapped item.

4. **The whole page re-renders on every search keystroke.**
   `onSearchInput()` rebuilt the full detail view and then tried to restore
   focus and caret position. This causes visible flicker and scroll movement,
   especially on low-end Android WebViews.

5. **Polling can re-render the page while the user is scrolling.**
   `startPolling()` refreshes the table detail every 12 seconds. The old
   `isUserInteracting()` only protected pending drafts and focused form fields;
   it did not treat recent scrolling or tapping as interaction.

6. **No persistent order feedback.**
   There was no sticky summary showing how many items were in the local draft,
   their total, or a always-reachable send action.

---

## 3. Root Cause

### 3.1 Single long document flow

The table-detail view is built in `renderTableDetail()`
(`backend/app/api/v1/pos_html.py:1862`). The menu is a normal `.card` in that
flow:

```text
table info card
game controls card
menu card          <- height varies by category/search result
draft card         <- conditionally inserted
committed items
customer
settlement
transfer/cancel
```

There is no `overflow-y` container around the menu. The browser therefore
scrolls the whole document, not the menu.

### 3.2 Full DOM replacement per interaction

The old handlers all called `renderTableDetail()`:

- `selectCategory()` — category tap;
- `onSearchInput()` — every search keystroke;
- `addDraftItem()` — product tap;
- `stepDraftNew()` / `stepCommittedQty()` — quantity changes.

`renderTableDetail()` ends with:

```js
el('detailContent').innerHTML = h;
```

This destroys and recreates every input, button, card and scroll context in the
detail view. Any height change in the menu propagates to the page.

### 3.3 Feedback is far from the action

`showMsg()` writes to `#msgBar`, which is defined near the top of `.container`
(`pos_html.py:1399` and the `msgBar` element in the body). The draft card is
rendered after the menu. A user tapping an item in the middle of the item grid
sees neither.

### 3.4 Category-first navigation adds an extra step

The old menu showed only category cards until a category was selected. This
forced at least two taps per order line and made the menu height change twice:
once from category grid to item grid, and again on the "back to categories"
action.

### 3.5 Polling guard is too narrow

`isUserInteracting()` (`pos_html.py:1361`) returned true only when:

- a local draft existed, or
- `formDirty` was set, or
- an input/select/textarea had focus inside the detail view.

A user who was reading or scrolling the menu was not considered "interacting",
so the 12-second poll could replace the DOM and move the content.

---

## 4. Reproduction

1. Open `/pos` on a phone-sized viewport (or narrow browser window).
2. Log in and open an occupied table.
3. Scroll down to the "افزودن سفارش کافه" menu.
4. Tap a category with a different number of products than the previous view.
5. Observe the page height change and the item grid move.
6. Tap a product.
7. Observe that the confirmation message is at the top of the page and the
   draft card is below the menu; scroll to verify the item was added.
8. Type in the search box and observe the full detail view rebuild on each
   keystroke.

---

## 5. Impact

- **Slower order entry:** every line item costs extra scroll and verification.
- **Mis-taps:** items move under the finger after category changes.
- **Uncertainty:** staff cannot tell whether a tap registered without leaving
  the menu area.
- **Low-end device friction:** full DOM rebuilds on each keystroke and tap are
  expensive on Android Lollipop-era WebViews, which this POS explicitly
  supports.
- **No data corruption:** the bug is presentation/interaction only; server
  order submission and draft state were already correct.

---

## 6. Fix Implemented

### 6.1 Independent menu pane

The menu card now contains:

- a fixed search field and quantity/note controls;
- a horizontally scrollable category-chip row (no dropdown);
- a `.menu-scroll` region with a stable height (`48vh`, `190px` minimum,
  `52vh`/`54vh` on wider screens) and `overflow-y: auto`;
- the product grid inside that region.

Filtering a category no longer changes the page height. The item grid scrolls
inside its own pane.

### 6.2 Category chips instead of category cards / dropdowns

All active categories are always visible as chips, including an "همه" chip.
Selecting a chip filters the item grid in place. There is no category dropdown
and no separate "back to categories" screen.

### 6.3 Partial rendering

New builders and render helpers:

- `buildMenuBodyHtml()` — chips + item grid;
- `buildMenuInnerHtml()` — search/options + menu body;
- `buildDraftInnerHtml()` — pending draft card;
- `buildCommittedInnerHtml()` — committed items;
- `renderMenuBody()` — replaces only `#menuBody`;
- `renderDraftSlot()` — replaces only `#draftSlot`;
- `renderCommittedSlot()` — replaces only `#committedCard`.

Category taps, search typing and item taps now update only the menu body and/or
draft slot. The table header, game controls, committed items, customer and
settlement cards are left untouched.

### 6.4 Persistent draft bar

A fixed bottom bar (`#cartBar`, `pos_html.py:1278`) shows:

- number of draft items;
- draft total;
- pending quantity-edit count;
- the last added item name;
- "پیش‌نویس" (scroll to draft) and "ارسال به سرور" actions.

The bar uses `aria-live="polite"` and is hidden when there is no draft or the
detail view is not active. `body.has-cart-bar` adds bottom padding so the bar
does not cover page content.

### 6.5 Immediate tap feedback

Tapping an item:

- adds it to the draft;
- briefly adds `.just-added` to the tapped card (CSS pulse);
- updates the bottom bar immediately with the item name and new count;
- preserves the menu pane's scroll position.

### 6.6 Scroll and polling protection

- Full renders preserve the menu pane's `scrollTop` and the page scroll
  position.
- Recent touch, mouse, keyboard and scroll activity marks the user as
  interacting for 8 seconds, so the 12-second poll does not replace the view
  mid-scroll.
- Search no longer sets `formDirty`, so normal polling can resume after the
  user stops typing.

### 6.7 Draft placement

The draft card is rendered after the committed-items card, not between the menu
and committed items. This prevents a newly appearing draft card from shifting
the committed-item +/- controls under the user's finger.

---

## 7. Before / After

| Scenario | Before | After |
|---|---|---|
| Tap category | Full detail re-render; page height changes | Only menu body re-renders; pane height fixed |
| Tap product | Full detail re-render; feedback at page top | Menu pane stays put; card pulse + bottom bar update |
| Type search | Full detail re-render per keystroke | Only menu body re-renders; focus stays |
| Change committed quantity | Full detail re-render | Only committed/draft slots update |
| Poll while scrolling | Could replace the DOM | Recent activity suppresses refresh |
| Find categories | Category cards, then back button | Always-visible horizontal chips |
| Verify add | Scroll to top message or draft card | Fixed bottom bar shows item/count/total |

---

## 8. Validation

- Extracted the embedded script and checked it with `node --check`: **syntax OK**.
- Re-ran the ES5 token guard used by
  `backend/tests/test_pos_basic_html.py` against the rendered body:
  no `const`, `let`, arrow functions, template literals, `fetch`, `Promise`,
  `async`, `await`, `class`, or spread syntax.
- Re-checked the existing test's required strings and CSS markers:
  `.pos-grid`, `.cat-card, .item-card`, `display: inline-block`,
  `vertical-align: top`, `width: 48%`, `@media (min-width: 600px)`,
  `word-wrap: break-word`, `overflow-wrap: break-word`, `selectCategory`,
  `itemSearchInput`, `ارسال به سرور`, `ادامه بازی`, `isUserInteracting`,
  `xhr.timeout`.
- Ran a mocked DOM harness covering:
  initial render, category filtering, search filtering, add item, draft
  merging, cart-bar count/total, committed quantity increment, draft decrement,
  and discard. Result: **DOM HARNESS OK**.

The backend test suite could not be run in this environment because the Python
virtual environment with `fastapi` / `pytest` is not installed. The static and
mocked-DOM checks above cover the changed UI logic.

---

## 9. Files Changed

- `backend/app/api/v1/pos_html.py` — menu pane, category chips, partial
  rendering, bottom draft bar, scroll/polling guards.
- `docs/POS_MENU_UX_BUG_REPORT.md` — this report.

---

## 10. Follow-Up Recommendations

1. Add a Playwright/browser regression test that taps a category and asserts
   the menu pane's `scrollTop` and bounding box do not move.
2. Add a visual test at 375px width for: category switch, item add, and
   committed quantity change.
3. Consider moving the customer/payment/transfer `<select>` controls to
   button-based pickers if "no dropdowns" is intended globally, not only for
   the menu.
4. Consider a compact "recently added" strip inside the menu pane if staff
   frequently add several lines with notes.
