# UI/UX Audit — Boardgame Café Management System

- **Date:** 2026-12-16
- **Project:** `boardgame-cafe`
- **Scope reviewed:** `frontend/src/app/**`, `frontend/src/components/**`, `backend/app/api/v1/pos_html.py`
- **Audience:** product owner, frontend developer, backend developer, QA
- **Method:** static code and UI-pattern review. Runtime browser QA was not possible in this environment because the frontend/backend services were not running and browser automation was unavailable.
- **Important limitation:** This report identifies issues from source code and layout patterns. It does **not** replace a live browser pass with real data, real printers, low-end tablets, and screen readers. A runtime verification plan is included in §11 and §12.

---

## 1. Executive Summary

The application has a strong functional foundation: RTL Persian layout, a token-based theme, a shared focus-visible ring, reduced-motion support, print styles, role-aware navigation, and a central API layer. The main problem is not missing features; it is **interaction density and inconsistent UX primitives**.

The highest-risk findings are:

1. **Destructive and irreversible actions are not safely designed.** There are 42 native `confirm()` calls in the frontend and 8 more in the basic HTML POS. Permanent deletion, clearing audit logs, cancelling a table, and wiping/importing backups all rely on browser dialogs with no consequence summary, no typed confirmation, and no consistent danger hierarchy.
2. **Every modal is a custom `fixed inset-0` overlay without dialog semantics.** No `role="dialog"`, `aria-modal`, focus trap, Escape handling, focus restoration, or body scroll lock exists in the frontend. Keyboard and screen-reader users can lose context or interact with content behind the overlay.
3. **API failures are frequently silent.** There are 330 `catch` blocks in the frontend; many ignore errors completely. A failed load can look identical to “no data,” leaving staff unsure whether there are no orders or the server is down.
4. **Table cards are action-heavy.** A single table card can show many equal-weight buttons: manage/edit, add player, change game, change price, transfer, stop/resume, checkout, print provisional invoice, cancel, and mark empty. The primary next action is not visually dominant, and destructive actions sit close to normal actions.
5. **Touch targets and text are too small for café devices.** The codebase contains 1,035 occurrences of `text-[9px]`, `text-[10px]`, `text-[11px]`, `w-6 h-6`, `w-7 h-7`, or `p-1.5` patterns. Many primary actions are 24–28px icon buttons, below the 44px mobile target guidance.
6. **Icon-only controls lack accessible names.** There are 157 `title=` attributes, but `title` is not a reliable accessible name and does not help touch users. Many edit/delete/close/view buttons have only an emoji or icon.
7. **Forms are not programmatically labelled.** Only 8 `htmlFor=` attributes exist in the frontend, against 139 `placeholder=` attributes. Most modal forms use a visual `<label>` without `htmlFor`/`id`, and validation errors appear only as transient toasts.
8. **Mobile navigation hides most of the application.** The bottom nav exposes only 7 destinations, has no “More” overflow, and uses exact-match active states. Settings, reports, employees, staff accounts, inventory, shelves, game services, audit, backup, and QR catalog are not reachable from mobile bottom navigation.

**Overall risk:** High for daily operations on tablets/phones and for accessibility compliance. The most urgent work is a shared interaction layer (`Modal`, `ConfirmDialog`, `IconButton`, `FormField`, `AsyncState`, `DataTable`) plus a focused redesign of the dashboard/table cards, orders, checkout, and invoices.

---

## 2. Severity Model

| Severity | Meaning | Examples |
|---|---|---|
| **Critical** | Can cause data loss, wrong charges, or an unrecoverable action; must be fixed before relying on the UI in production | Permanent delete, clear logs, cancel table, backup restore/wipe |
| **High** | Blocks a core workflow, creates frequent errors, or fails accessibility for keyboard/screen-reader/mobile users | Modal semantics, silent API errors, action overload, tiny targets, missing labels |
| **Medium** | Causes friction, confusion, or inefficient work but has a workaround | Dense tables, inconsistent search, jargon, missing pagination, weak empty states |
| **Low** | Polish, consistency, or secondary usability issue | Copy typos, print/export polish, minor visual inconsistencies |

---

## 3. What Already Works

These patterns should be preserved and extended rather than replaced:

- **RTL and Persian-first shell:** `frontend/src/app/layout.tsx` sets `lang="fa"` and `dir="rtl"`; Vazirmatn is self-hosted to avoid external font dependency.
- **Theme tokens and dark-mode foundation:** `frontend/src/app/globals.css` defines semantic variables and a global `:focus-visible` ring.
- **Reduced motion support:** `globals.css` includes reduced-motion handling.
- **Print support:** print styles exist for invoices, receipts, reports, shopping lists, and QR sheets.
- **Role-aware navigation:** `Sidebar.tsx` and `MobileBottomNav.tsx` filter routes by role and Normal Cafe Mode.
- **Accessible login form:** `frontend/src/app/login/page.tsx` uses connected labels and autocomplete attributes.
- **Central API error handling:** `frontend/src/lib/api.ts` handles 401 redirects and error parsing.
- **Visibility-aware polling:** `useVisibilityPolling` avoids polling hidden tabs.
- **Some good ARIA already exists:** navigation landmarks have `aria-label`; some quantity controls have `aria-label`; the basic POS uses `role="status"` and `aria-live` for the cart bar.
- **Normal Cafe Mode blocker handling:** `NormalCafeModeSettingsSection.tsx` shows blockers before disabling confirmation, which is a good pattern to generalize.

---

## 4. Global Evidence Snapshot

| Signal | Count / result | Why it matters |
|---|---:|---|
| Native `confirm()` in frontend | **42** | Inconsistent, inaccessible, easy to dismiss accidentally, poor mobile WebView experience |
| Native `confirm()` in POS HTML | **8** | Same issue in the standalone POS surface |
| `role="dialog"` / `aria-modal` in frontend | **0** | No modal is exposed as a dialog to assistive technology |
| `catch` blocks in frontend | **330** | Many silently ignore failures; error state is not distinguishable from empty state |
| Tiny text/target utility occurrences | **1,035** | `text-[9px]`, `text-[10px]`, `text-[11px]`, `w-6 h-6`, `w-7 h-7`, `p-1.5` |
| `title=` attributes | **157** | Often used instead of accessible names |
| `placeholder=` attributes | **139** | Often used instead of visible labels |
| `htmlFor=` attributes | **8** | Most form fields are not programmatically labelled |
| `overflow-x-auto` containers | **46** | Many wide tables rely on horizontal scrolling, especially on mobile |
| Fixed table layouts (`tableLayout: 'fixed'`) | **16** | Columns can be squeezed unreadably on narrow screens |
| `window.print()` calls | **12** | No consistent preview/print workflow |
| `<h1>` elements across route files | **10** | Many pages start at `<h2>`; heading hierarchy is inconsistent |

> Counts are static source signals, not unique defect counts. They are useful for prioritizing systemic fixes.

---

## 5. Issue Catalog

### 5.1 Critical

#### UX-001 — Destructive actions are not safely designed

**Severity:** Critical  
**Areas:** global, tables, invoices, inventory, employees, settings, backup, audit, POS

**Evidence**

- 42 native `confirm()` calls in `frontend/src/app/**` and `frontend/src/components/**`.
- Examples:
  - `frontend/src/app/page.tsx:195` — stop game.
  - `frontend/src/app/page.tsx:211` — cancel table/session.
  - `frontend/src/app/page.tsx:214` — optional kitchen cancellation receipt.
  - `frontend/src/app/tables/page.tsx:227`, `:342`, `:372`, `:389` — transfer/stop/delete table flows.
  - `frontend/src/app/invoices/page.tsx:1287`, `:1298`, `:1309` — trash, restore, permanent delete.
  - `frontend/src/app/inventory/items/page.tsx:172`, `:185` — deactivate and permanent delete.
  - `frontend/src/app/employees/page.tsx:167`, `:197`, `:357` — permanent delete, delete, delete shift.
  - `frontend/src/app/backup/page.tsx:96`, `:124` — export/import operations.
  - `frontend/src/app/audit/page.tsx:45` — clear all audit logs.
  - `backend/app/api/v1/pos_html.py:1487`, `:1596`, `:2233`, `:2234`, `:2282`, `:2320`, `:2343`, `:2344` — POS confirmations.
- Permanent delete warnings are long Persian paragraphs inside a browser dialog, with no visual separation between “delete”, “deactivate”, “cancel”, and “restore”.
- No typed confirmation exists for permanent deletion, clearing logs, or destructive backup restore.

**User impact**

- A staff member can confirm the wrong action because the browser dialog is visually detached from the card/row that triggered it.
- Long warnings are hard to scan on a phone.
- The same visual pattern is used for reversible and irreversible operations, so users learn to click “OK” quickly.
- On iOS/Android WebViews, native dialogs are inconsistent and may lose focus or look like a system error.

**Recommendation**

- Replace all native `confirm()` with a shared `ConfirmDialog`.
- Use three explicit tones: `default`, `warning`, and `danger`.
- For irreversible operations, require a typed confirmation (for example, the invoice number, item name, or `DELETE`).
- Show a consequence summary with counts and affected records before confirming.
- Separate destructive actions from primary actions visually and spatially.

**Technical fix**

Create a promise-based confirmation service:

```tsx
type ConfirmOptions = {
  title: string;
  description?: React.ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: 'default' | 'warning' | 'danger';
  requireText?: string;
};

const confirmed = await confirmAction({
  title: 'حذف دائمی کالا',
  description: `کالای «${item.name}» از رسپی‌ها، رسیدها و لیست خرید حذف می‌شود.`,
  confirmLabel: 'حذف دائمی',
  tone: 'danger',
  requireText: item.name,
});
if (!confirmed) return;
```

Implementation requirements:

- Render through the shared `Modal` primitive (portal + focus trap).
- Default focus goes to **Cancel**, never the destructive button.
- Escape closes the dialog; focus returns to the trigger.
- Disable confirm until `requireText` matches exactly.
- Use `role="alertdialog"` for destructive confirmation.

**Acceptance criteria**

- No `confirm(` calls remain in `frontend/src` or `pos_html.py`.
- Every permanent delete/clear/wipe flow requires typed confirmation.
- Keyboard-only users can cancel with Escape and confirm with Enter only after the required text is entered.
- Screen readers announce the title, consequence summary, and confirm/cancel labels.

---

### 5.2 High

#### UX-002 — Modals lack dialog semantics, focus management, and scroll locking

**Severity:** High  
**Areas:** global, every modal

**Evidence**

- `rg` found **0** occurrences of `role="dialog"` or `aria-modal` in `frontend/src`.
- Custom overlays appear in:
  - `frontend/src/components/StartSessionModal.tsx:145-160`
  - `frontend/src/components/CheckoutModal.tsx:952-974`
  - `frontend/src/components/TableCafeOrdersModal.tsx:283`
  - `frontend/src/components/TablePlayersModal.tsx:416`, `:709`, `:815`, `:930`, `:994`, `:1146`
  - `frontend/src/components/ChangeGameModal.tsx:178`
  - `frontend/src/components/ResumeGameModal.tsx:168`
  - `frontend/src/components/QrScannerModal.tsx:359`
  - `frontend/src/components/TableGameServicesModal.tsx:103`
  - `frontend/src/app/reservations/page.tsx:373-386`
  - `frontend/src/app/customers/page.tsx:400-419`
  - `frontend/src/app/boardgames/page.tsx:657+`
  - `frontend/src/app/tables/page.tsx:982-1200`
  - `frontend/src/app/invoices/page.tsx:2003+`
  - `frontend/src/app/settings/page.tsx` and `frontend/src/components/settings/SettingsModals.tsx`
- Close buttons are often icon-only with no `aria-label`, e.g. `StartSessionModal.tsx:157`, `CheckoutModal.tsx:971`, `reservations/page.tsx:385`, `customers/page.tsx:414`.
- Backdrop click behavior is inconsistent: some overlays close on backdrop click, others do not.
- Body scroll is not locked behind overlays.

**User impact**

- Keyboard users can tab into the page behind the modal.
- Screen-reader users are not told that a dialog opened or what its title is.
- Escape does not close most dialogs.
- On mobile, the page can scroll behind the overlay, causing the modal to move or lose context.
- Closing a modal can leave focus on `body`, forcing keyboard users to restart navigation.

**Recommendation**

- Build one shared `Modal` component and migrate every overlay to it.
- Require a visible heading referenced by `aria-labelledby`.
- Add a consistent close button with `aria-label="بستن"`.
- Trap focus, close on Escape, restore focus, and lock body scroll.

**Technical fix**

```tsx
export function Modal({ open, onClose, labelledBy, children }: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      if (event.key === 'Tab') trapFocus(event, dialogRef.current);
    };
    document.addEventListener('keydown', onKeyDown);

    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = previousOverflow;
      previous?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-xs"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        {children}
      </div>
    </div>,
    document.body
  );
}
```

Use `focus-trap-react` or a small internal trap helper. For nested modals, use a stack so Escape closes only the topmost dialog.

**Acceptance criteria**

- Every overlay has `role="dialog"` or `role="alertdialog"`, `aria-modal="true"`, and a labelled title.
- Tab/Shift+Tab stays inside the dialog.
- Escape closes the topmost dialog.
- Focus returns to the element that opened the dialog.
- Background scroll is locked while the dialog is open.

---

#### UX-003 — Silent API failures make “empty” indistinguishable from “broken”

**Severity:** High  
**Areas:** global, dashboard, orders, customers, reservations, boardgames, inventory, audit, backup

**Evidence**

- 330 `catch` blocks exist in the frontend; many are empty or contain only `// Ignored`.
- Examples:
  - `frontend/src/app/page.tsx:275-289` — dashboard load failures ignored.
  - `frontend/src/app/orders/page.tsx:103-124` — order data load failures ignored.
  - `frontend/src/app/customers/page.tsx:56-69` — customer load failures ignored.
  - `frontend/src/app/reservations/page.tsx:122-144` — reservation load failures ignored.
  - `frontend/src/app/boardgames/page.tsx:102`, `:113` — filter/personnel fetch failures ignored.
  - `frontend/src/components/AppGuard.tsx:29-38` — license status fetch failure ignored.
  - `frontend/src/app/employees/page.tsx:91`, `:113` — employee and shift load failures ignored.
  - `frontend/src/app/shelves/page.tsx:47` — shelf load failure ignored.
  - `frontend/src/app/inventory/receipts/page.tsx:208` — item list load failure ignored.
  - `frontend/src/app/inventory/adjustments/page.tsx:118` — item list load failure ignored.
  - `frontend/src/app/audit/page.tsx:75` — audit log load failure ignored.

**User impact**

- Staff see an empty table and assume there are no orders/reservations/customers.
- There is no retry button, so the only recovery is a full page refresh.
- A transient network failure can look like data loss.
- Error toasts are transient and can disappear before the user reads them.

**Recommendation**

- Standardize async state as `{ data, loading, error, empty, retry }`.
- Never render an empty state when `error` is set.
- Provide a persistent inline error panel with a retry button.
- Log unexpected errors to the console in development and optionally to an observability sink in production.

**Technical fix**

```ts
export function useAsyncData<T>(loader: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{
    data: T | null;
    loading: boolean;
    error: Error | null;
  }>({ data: null, loading: true, error: null });

  const load = useCallback(async () => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const data = await loader();
      setState({ data, loading: false, error: null });
    } catch (error) {
      setState({ data: null, loading: false, error: toError(error) });
    }
  }, deps);

  useEffect(() => {
    void load();
  }, [load]);

  return { ...state, retry: load };
}
```

Create shared `ErrorState` and `EmptyState` components:

- `ErrorState`: icon, short Persian message, “تلاش مجدد”, optional technical detail in a collapsible section.
- `EmptyState`: icon, explanation, primary CTA, optional “پاک‌سازی فیلترها”.

**Acceptance criteria**

- Every data-loading screen distinguishes `loading`, `error`, and `empty`.
- Every error state has a retry action.
- No `catch {}` remains around user-visible data loads without an explicit reason.

---

#### UX-004 — Table cards overload staff with competing actions

**Severity:** High  
**Areas:** dashboard, tables

**Evidence**

- Dashboard table cards: `frontend/src/app/page.tsx:716-758`, `:764-830`, `:841-943`.
- Tables page cards: `frontend/src/app/tables/page.tsx:777-854`, `:908-975`.
- Actions visible on or around one table include:
  - “مدیریت و ویرایش”
  - “افزودن بازیکن”
  - “مدیریت بازیکنان و ویرایش زمان‌ها”
  - “تغییر قیمت بازی”
  - “تغییر / افزودن بازی”
  - “انتقال میز به میز آماده دیگر”
  - “توقف بازی” / “ادامه بازی”
  - “پایان میز و صدور فاکتور”
  - “چاپ پیش‌فاکتور”
  - “لغو میز” / “آزادسازی و لغو میز”
- “لغو میز” is visually close to checkout/primary actions and uses similar button styling.

**User impact**

- Staff must scan a dense card to find the next action.
- On a tablet, adjacent buttons are easy to mis-tap.
- The primary action (checkout, add order, start game) is not visually dominant.
- Destructive actions are too easy to reach during normal service.

**Recommendation**

- Use one primary action per card state:
  - Empty table: “شروع بازی” or “باز کردن میز”.
  - Active game: “مدیریت میز” or “تسویه”.
  - Active café-only table: “افزودن سفارش” or “تسویه”.
- Put secondary actions in a “More” menu or a dedicated “مدیریت میز” sheet.
- Keep destructive actions at the bottom of the menu, separated by a divider and danger styling.
- Show a short status summary and next-step hint at the top of the card.

**Technical fix**

- Introduce `TableCard` with a `primaryAction` prop and an `actions` array.
- Use a `DropdownMenu`/`BottomSheet` component for secondary actions.
- Add `aria-haspopup="menu"` and `aria-expanded` to the “More” trigger.
- On mobile, render the action sheet from the bottom with 44px rows.

**Acceptance criteria**

- Each table card has exactly one visually primary action.
- Destructive actions require opening a secondary menu and then a confirmation dialog.
- No destructive button sits directly beside checkout without separation.
- All action labels are readable at 375px width.

---

#### UX-005 — Touch targets and essential text are too small

**Severity:** High  
**Areas:** global, orders, invoices, boardgames, inventory, tables, shelves, staff accounts

**Evidence**

- 1,035 occurrences of tiny text/target utilities.
- Examples:
  - `frontend/src/app/orders/page.tsx:417` — `w-7 h-7` add button.
  - `frontend/src/app/orders/page.tsx:508`, `:515`, `:596`, `:604`, `:611` — `w-6 h-6` quantity/edit/delete buttons.
  - `frontend/src/app/invoices/page.tsx:1882-1955` — icon-only row actions with `p-1.5`.
  - `frontend/src/app/boardgames/page.tsx:621-647` — icon-only edit/delete.
  - `frontend/src/app/inventory/items/page.tsx:373-405` — icon-only actions.
  - `frontend/src/app/tables/page.tsx:574-589` — edit/delete icons.
  - `frontend/src/app/shelves/page.tsx:879`, `:901`, `:924`, `:928` — `text-[9px]` labels and tiny move/delete controls.
  - `frontend/src/app/employees/page.tsx:635`, `:642`, `:648`, `:881`, `:887` — small icon actions.
  - `frontend/src/app/staff-accounts/page.tsx:298`, `:305`, `:313` — small 11px action buttons.

**User impact**

- Staff using a phone or tablet mis-tap quantity controls and delete buttons.
- 9–11px text is hard to read under café lighting or on low-end displays.
- The interface fails WCAG 2.2 target-size expectations and common mobile 44px guidance.
- `title` tooltips do not help touch users.

**Recommendation**

- Enforce a minimum 44×44px hit area for interactive controls on mobile.
- Use at least 12px for secondary metadata and 14px for essential labels/actions.
- Increase contrast for `text-slate-400`/`text-slate-500` on light backgrounds and equivalent dark tokens.
- Replace tiny icon-only controls with labelled buttons or an overflow menu.

**Technical fix**

- Add `IconButton` with a minimum `h-11 w-11` hit area on mobile and `aria-label`.
- Add a typography scale: `text-xs` minimum for metadata, `text-sm` for body, `text-base` for primary actions.
- Audit `text-slate-400` and `text-slate-500` against the semantic text tokens; define `--text-faint` only for non-essential decoration.
- Use `gap-2`/`gap-3` between adjacent controls to reduce mis-taps.

**Acceptance criteria**

- All primary and destructive controls have at least a 44px hit area at 375px width.
- No essential label is below 12px.
- Contrast meets WCAG AA for normal text in both themes.

---

#### UX-006 — Icon-only controls lack accessible names

**Severity:** High  
**Areas:** global, tables, invoices, boardgames, inventory, customers, modals

**Evidence**

- 157 `title=` attributes; many are the only text for icon buttons.
- Examples:
  - `frontend/src/app/page.tsx:1016-1021` — table picker close button has no `aria-label`.
  - `frontend/src/app/tables/page.tsx:576-589` — edit/delete icon buttons only have `title`.
  - `frontend/src/app/invoices/page.tsx:1882-1955` — view/print/excel/edit/void/delete icons only.
  - `frontend/src/app/boardgames/page.tsx:633-647` — edit/delete icons.
  - `frontend/src/app/customers/page.tsx:378-385` — delete icon.
  - `frontend/src/app/inventory/items/page.tsx:382-404` — icon actions.
  - `frontend/src/app/employees/page.tsx:635-649`, `:881-888` — icon actions.
  - `frontend/src/app/game-services/page.tsx:300-330` — edit/pause/delete icons.
  - `frontend/src/components/StartSessionModal.tsx:157`, `CheckoutModal.tsx:971`, `reservations/page.tsx:385`, `customers/page.tsx:414` — close icons.

**User impact**

- Screen readers announce “button” or an emoji, not the action.
- Voice-control users cannot target the control by name.
- Touch users cannot discover what an icon means.

**Recommendation**

- Create an `IconButton` component that requires `aria-label`.
- Keep `title` only as an optional tooltip, never as the accessible name.
- Use visible labels for high-frequency actions; use icons only for secondary/overflow actions.

**Technical fix**

```tsx
type IconButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string;
  icon: React.ReactNode;
};

export function IconButton({ label, icon, className, ...props }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`inline-flex h-11 w-11 items-center justify-center rounded-lg ${className ?? ''}`}
      {...props}
    >
      {icon}
    </button>
  );
}
```

**Acceptance criteria**

- Every icon-only button has a non-empty accessible name.
- No button relies on `title` alone.
- Screen-reader smoke test announces every row action by name.

---

#### UX-007 — Forms lack connected labels, inline errors, and input hints

**Severity:** High  
**Areas:** global, modals, settings, inventory, boardgames, employees

**Evidence**

- Only 8 `htmlFor=` attributes in the frontend; 139 `placeholder=` attributes.
- Examples:
  - `frontend/src/components/StartSessionModal.tsx:166`, `:308`, `:334`, `:382` — labels not associated with inputs.
  - `frontend/src/components/CheckoutModal.tsx:1301-1343` — customer form labels lack `htmlFor`/`id`.
  - `frontend/src/app/reservations/page.tsx:391-410`, `:416-440`, `:488-517` — labels not programmatically connected.
  - `frontend/src/app/settings/page.tsx:748-756` — label not connected.
  - `frontend/src/app/inventory/items/page.tsx:441+` — labels not connected.
  - `frontend/src/app/game-services/page.tsx:360-440` — modal labels not connected.
  - `frontend/src/app/employees/page.tsx:977-1205` — multiple modal labels not connected.
  - `frontend/src/app/backup/page.tsx:315`, `:445` — path inputs lack connected labels.
- Validation errors are mostly transient toasts, not inline messages.
- Numeric/phone inputs often lack `inputMode`, `type="tel"`, and format hints.

**User impact**

- Screen readers cannot identify fields reliably.
- Users cannot tell which field caused a validation error after the toast disappears.
- Phone numbers and currency values are harder to enter on mobile.
- Required fields are marked with a visual asterisk but not `required`/`aria-required` consistently.

**Recommendation**

- Build a `FormField` wrapper that generates an `id`, connects `label`, renders inline error text, and wires `aria-invalid`/`aria-describedby`.
- Use `type="tel"`/`inputMode="tel"` for phone fields and `inputMode="decimal"` for numeric fields.
- Keep validation errors next to the field until corrected.

**Technical fix**

```tsx
export function FormField({
  label,
  error,
  hint,
  required,
  children,
}: FormFieldProps) {
  const id = useId();
  const errorId = `${id}-error`;
  const hintId = `${id}-hint`;

  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-bold">
        {label} {required && <span aria-hidden="true">*</span>}
      </label>
      {React.cloneElement(children, {
        id,
        'aria-invalid': Boolean(error),
        'aria-describedby': [hint && hintId, error && errorId].filter(Boolean).join(' ') || undefined,
        'aria-required': required || undefined,
      })}
      {hint && <p id={hintId} className="mt-1 text-[11px] text-slate-500">{hint}</p>}
      {error && <p id={errorId} role="alert" className="mt-1 text-[11px] text-rose-600">{error}</p>}
    </div>
  );
}
```

**Acceptance criteria**

- Every input/select/textarea has a programmatic label.
- Validation errors are inline, persistent, and linked with `aria-describedby`.
- Phone fields use `type="tel"` and numeric fields use appropriate `inputMode`.
- Required fields are announced as required.

---

#### UX-008 — Mobile navigation hides most modules and active states are exact-match

**Severity:** High  
**Areas:** global shell

**Evidence**

- `frontend/src/components/MobileBottomNav.tsx:22-38` exposes only:
  - داشبورد، میزها، فاکتورها، بازی‌ها، سفارشات، رزرواسیون، مشتریان.
- It omits settings, reports, employees, staff accounts, inventory, shelves, game services, audit, backup, and QR catalog.
- Seven tabs are rendered with 11px labels; there is no “More” overflow.
- `MobileBottomNav.tsx:48` and `Sidebar.tsx:93`, `:129`, `:159` use `pathname === item.href`.
- Nested routes such as `/inventory/items/1`, `/boardgames/qr-catalog`, and `/inventory/receipts` do not highlight their parent navigation item.
- Desktop sidebar has many sections with no collapse/search.

**User impact**

- Mobile users cannot discover inventory or admin tools from the bottom nav.
- Users on nested routes lose their location in the navigation.
- Seven small tabs increase mis-taps and crowd the bottom edge.

**Recommendation**

- Use 4–5 primary mobile destinations plus a “More” button that opens a bottom sheet with grouped links.
- Use prefix-aware active matching: exact match for `/`, otherwise `pathname === href || pathname.startsWith(href + '/')`.
- Add `aria-current="page"` only for the best match.
- Consider collapsible sidebar groups or a quick nav search for desktop.

**Technical fix**

```ts
function isNavActive(pathname: string, href: string) {
  if (href === '/') return pathname === '/';
  return pathname === href || pathname.startsWith(`${href}/`);
}
```

For the mobile “More” sheet, reuse the shared `Modal`/bottom-sheet primitive and group links by “عملیات روزمره”, “انبار”, and “مدیریت”.

**Acceptance criteria**

- Mobile users can reach every permitted module from the bottom nav within two taps.
- Nested routes highlight the correct parent.
- Bottom nav has at most 5 items plus “More”.

---

#### UX-009 — Orders flow has risky defaults and high-friction product selection

**Severity:** High  
**Areas:** orders

**Evidence**

- `frontend/src/app/orders/page.tsx:116-118` auto-selects the first table on load.
- `frontend/src/app/orders/page.tsx:322-425` product cards use a tiny `w-7 h-7` plus button; no product search field; no quantity entry on the product card.
- `frontend/src/app/orders/page.tsx:486-537` cart is a small `max-h-56` scroll area; no sticky mobile cart; no per-item notes; no clear feedback near the tapped product.
- `frontend/src/app/orders/page.tsx:542-624` active orders list has no filter/search/pagination; quantity controls are `w-6 h-6`.
- Tabs at `frontend/src/app/orders/page.tsx:349-375` lack tab semantics.

**User impact**

- Staff can submit an order to the wrong table because the first table is silently preselected.
- Adding multiple items requires many small taps and scrolling to verify the cart.
- On a phone, the cart can be off-screen while the user is browsing products.
- Active orders become hard to scan as the list grows.

**Recommendation**

- Start with an explicit “انتخاب میز” placeholder; do not auto-select a table.
- Add product search and category chips.
- Use larger add buttons and show a brief confirmation at the tap point.
- Make the cart sticky on mobile with item count, total, and “ثبت سفارش”.
- Add filter/search and pagination for active orders.

**Technical fix**

- Use a `ProductPicker` with `useDeferredValue`/debounced search.
- Use a `StickyCartBar` fixed above the mobile bottom nav.
- Use `aria-live="polite"` for “به سبد اضافه شد” feedback.
- Use `role="tablist"`, `role="tab"`, `aria-selected`, and `role="tabpanel"` for the order tabs.

**Acceptance criteria**

- No table is selected until the user chooses one.
- Product search works without a full page reload.
- Mobile cart is always reachable while browsing products.
- Adding an item produces immediate local feedback without scrolling.

---

#### UX-010 — Invoices page is extremely dense and mobile-hostile

**Severity:** High  
**Areas:** invoices

**Evidence**

- `frontend/src/app/invoices/page.tsx:1762-1968` — wide table with many columns and up to 7 icon actions per row.
- No pagination.
- Row checkboxes lack accessible labels.
- Select-all checkbox only has a `title`.
- Horizontal scroll on mobile; action cluster can overflow.
- Status filter mixes English codes in parentheses: `PAID`, `OPEN`, `PARTIALLY_PAID`, `VOID`, `CANCELLED` at `frontend/src/app/invoices/page.tsx:1623-1627`.
- Empty state at `:1767` has no “clear filters” CTA.
- 12 `window.print()` calls exist across the app, including invoice print flows.

**User impact**

- Staff must horizontally scroll to reach actions.
- Icon-only actions are hard to distinguish and easy to mis-tap.
- Bulk selection is not accessible.
- English status codes confuse non-technical staff.

**Recommendation**

- Use a responsive `DataTable`: desktop table + mobile cards.
- Add pagination and sticky table header.
- Replace icon-only row actions with a labelled overflow menu.
- Use plain Persian status labels; move codes to tooltips/help text.
- Add a bulk action bar and a “پاک‌سازی فیلترها” CTA in empty states.

**Technical fix**

- Build `DataTable<T>` with `columns`, `rowActions`, `mobileCard`, `page`, `pageSize`, and selection props.
- Use native `<input type="checkbox" aria-label={`انتخاب فاکتور ${invoice.invoice_number}`} />`.
- Use `aria-live` to announce “۳ فاکتور انتخاب شد”.
- Keep print/export actions in a toolbar, not per-row icon clusters.

**Acceptance criteria**

- Invoices are usable at 375px without horizontal scrolling.
- Every row action has a visible label or accessible menu label.
- Bulk selection is keyboard-accessible.
- Status labels are Persian-first.

---

#### UX-011 — Settings page has inconsistent save models and no section navigation

**Severity:** High  
**Areas:** settings

**Evidence**

- `frontend/src/app/settings/page.tsx:693-940` is a long single scroll with many independent cards and save buttons.
- Currency change saves immediately at `:907-926`, while other cards require explicit save.
- No unsaved-changes indicator, no section navigation/TOC, no sticky save.
- Jargon mixed into Persian UI: “Normal Cafe Mode”, “License”, “Ed25519”, “Google Sheets”, “Cron”, “POS”, “WAC”, “SKU”, “HTML”, “JSON”.
- `frontend/src/components/NormalCafeModeSettingsSection.tsx:120-195` confirmation modal lacks dialog semantics.
- `frontend/src/components/LicenseSettingsSection.tsx:168-214` textarea has no associated label; file input is hidden inside a label; copy installation ID button can overflow.
- `frontend/src/app/settings/page.tsx:1076`, `:1264`, `:1388` use English parentheticals in section titles.

**User impact**

- Users cannot tell which changes are saved and which require a button.
- A long settings page is hard to navigate on mobile.
- Technical terms reduce confidence for café staff.
- Immediate-save currency changes can surprise users.

**Recommendation**

- Add a sticky settings sub-navigation with sections.
- Use one consistent save model: either explicit “ذخیره” per section or immediate save with clear “ذخیره شد” feedback. Do not mix silently.
- Add an unsaved-changes indicator and a “ذخیره همه” action where appropriate.
- Move technical terms into help text/tooltips; keep Persian-first labels.

**Technical fix**

- Use `SettingsSection` wrapper with `id`, `title`, `description`, and `dirty` state.
- Use `useUnsavedChangesWarning` for forms with explicit save.
- For immediate-save controls, show a small “ذخیره شد” inline status and disable while saving.
- Use `FormField` for license textarea and file input.

**Acceptance criteria**

- Every setting clearly communicates whether it auto-saves or requires a save action.
- Settings sections are reachable from a sticky TOC.
- Technical terms are explained in Persian help text.

---

### 5.3 Medium

#### UX-012 — Dashboard filters, legend, and search are unclear on mobile

**Severity:** Medium  
**Areas:** dashboard

**Evidence**

- `frontend/src/app/page.tsx:459-474` — status legend uses `hidden md:flex`; mobile users lose the color legend.
- `frontend/src/app/page.tsx:478-550` — group tabs, “active” tab, unassigned tab, and search are in one dense bar.
- Search input has no visible label/`aria-label`: `frontend/src/app/page.tsx:539-545`.
- No result count for filtered tables and no empty state when filters match nothing.
- Group/status tabs lack `aria-pressed`/tab semantics.

**User impact**

- Mobile users cannot decode table status colors.
- Users do not know whether a filter is active or how many tables matched.
- Keyboard/screen-reader users cannot tell which filter is selected.

**Recommendation**

- Keep the legend accessible on mobile via a collapsible “راهنمای وضعیت” row.
- Add a result count and a clear-filters button.
- Use `aria-pressed` on filter chips or proper tab semantics.
- Add a visible label or `aria-label` to the search field.

**Technical fix**

- Use `FilterBar` with `role="group"` and `aria-label="فیلتر میزها"`.
- Use `aria-pressed` on toggle chips.
- Render `EmptyState` when `filteredTables.length === 0`.

**Acceptance criteria**

- Mobile users can view the status legend.
- Filter state is announced and visibly indicated.
- Empty filter results explain how to reset.

---

#### UX-013 — Reservations page has hidden phone search and limited editing

**Severity:** Medium  
**Areas:** reservations

**Evidence**

- `phoneSearch` state exists at `frontend/src/app/reservations/page.tsx:103` and is sent at `:128`, but no visible input was found in the rendered UI.
- Status tabs at `:263-285`; table at `:295-367`.
- Status `<select>` per row has no label.
- Delete icon-only button.
- No edit-reservation flow.
- No capacity-vs-party-size warning.
- Native confirm at `:224`.
- Table horizontally scrolls; no pagination.

**User impact**

- Staff cannot search by phone even though the data layer supports it.
- Editing a reservation requires deleting and recreating it.
- Over-capacity reservations are not warned about.

**Recommendation**

- Add a visible phone/name search field.
- Add an edit-reservation modal.
- Show a warning when party size exceeds table capacity.
- Add pagination and mobile card layout.

**Technical fix**

- Reuse `DataTable` and `FormField`.
- Add `ReservationFormModal` for create/edit.
- Validate `party_size <= table.capacity` and show an inline warning with an override reason if allowed.

**Acceptance criteria**

- Phone search is visible and works.
- Reservations can be edited without deletion.
- Capacity conflicts are surfaced before saving.

---

#### UX-014 — Customers search requires explicit action and table is dense

**Severity:** Medium  
**Areas:** customers

**Evidence**

- `frontend/src/app/customers/page.tsx:268-300` — search only on Enter/button; filter change auto-loads.
- Search input has placeholder only.
- Table at `:302-398` has many columns and three large action buttons plus delete icon per row.
- No pagination.
- Profile modal at `:400-533` lacks dialog semantics/focus trap.
- Empty state at `:307` has no CTA.

**User impact**

- Users type a search term and see no result until they press Enter or click “جستجو”.
- Dense rows are hard to scan on tablets.
- Empty results do not suggest creating a customer.

**Recommendation**

- Use debounced live search with a clear button.
- Add pagination and mobile card layout.
- Add a “ثبت مشتری جدید” CTA in the empty state.
- Move secondary row actions into an overflow menu.

**Technical fix**

- Use `useDebouncedValue(search, 300)` and call `loadCustomers` when it changes.
- Use `DataTable` mobile cards.
- Use `EmptyState` with `action={<Button onClick={openCreate}>ثبت مشتری جدید</Button>}`.

**Acceptance criteria**

- Search updates without explicit submit.
- Empty state offers a creation CTA.
- Table is readable at 375px.

---

#### UX-015 — Boardgames page exposes internal jargon and has a typo

**Severity:** Medium  
**Areas:** boardgames

**Evidence**

- `frontend/src/app/boardgames/page.tsx:617` — `is playing: yes/no` in English.
- `frontend/src/app/boardgames/page.tsx:338` — “Many-to-Many” and “Google Sheets” jargon.
- `frontend/src/app/boardgames/page.tsx:478` — “Original” in filter label.
- `frontend/src/app/boardgames/page.tsx:677`, `:789` — typo **“Owener”** instead of “Owner”.
- `frontend/src/app/boardgames/page.tsx:830-835` — “Many-to-Many” in personnel section.
- `frontend/src/app/boardgames/page.tsx:1093-1099` — spreadsheet headers include `Original (yes/no)`, `Owener (string)`, `is playing (yes/no)`.
- Seven filter controls in one row (`:408-506`); search requires button/Enter.
- Card actions include icon-only edit/delete (`:633-647`).

**User impact**

- English technical terms and typos reduce trust and comprehension.
- Seven filters in one row are hard to use on mobile.
- Users may not understand “Many-to-Many” or “Original”.

**Recommendation**

- Replace UI labels with Persian: “مالک بازی”, “اصالت بازی”, “در حال استفاده”, “پرسنل آموزش‌دهنده”.
- Keep spreadsheet/API field names in a separate advanced/export section.
- Fix “Owener” everywhere.
- Collapse advanced filters on mobile.

**Technical fix**

- Add a glossary/translation map for domain terms.
- Use `FilterDrawer` on mobile.
- Use `FormField` for the filter controls.

**Acceptance criteria**

- No user-facing English jargon or “Owener” typo remains in primary UI.
- Advanced spreadsheet terminology is isolated from daily use.

---

#### UX-016 — Reports are dense and charts lack accessible alternatives

**Severity:** Medium  
**Areas:** reports, inventory reports

**Evidence**

- `frontend/src/app/reports/page.tsx:243-299` — header/tabs.
- Tables use `tableLayout: 'fixed'` and `width: 100%` at `:617`, `:746`, `:829`, which can squeeze columns on small screens.
- No empty states for top lists.
- Charts are simple bars with no accessible table alternative; color-only encoding.
- `window.print()` direct at `:251`; no print preview.
- Export buttons show text-only progress.
- `frontend/src/app/inventory/reports/page.tsx:424`, `:490`, `:558`, `:612`, `:670` use fixed table layouts.

**User impact**

- Reports are hard to read on phones.
- Screen-reader users cannot access chart data.
- Printing may produce cramped columns.

**Recommendation**

- Add a “نمایش جدول داده” alternative for every chart.
- Use responsive cards or horizontal scroll with minimum column widths.
- Add empty states for top lists.
- Add a print preview step and clear export progress.

**Technical fix**

- Create `ResponsiveTable` with `min-w-[...]` per column and mobile card fallback.
- Add visually hidden data tables for charts.
- Use `aria-label`/`role="img"` summaries for charts and a toggle to show the table.

**Acceptance criteria**

- Every chart has a text/table alternative.
- Report tables remain readable at 375px.
- Print preview is available before printing.

---

#### UX-017 — Inventory pages are dense, jargon-heavy, and risky

**Severity:** Medium  
**Areas:** inventory

**Evidence**

- `frontend/src/app/inventory/items/page.tsx:218-291` — filter bar has unlabeled selects (`:257-278`), search placeholder only.
- Table at `:293-420` has 9 columns, no pagination, tiny icon actions at `:373-405`.
- Permanent delete uses native confirm with long warning (`:185`).
- Dashboard uses jargon “WAC” (`frontend/src/app/inventory/page.tsx:139`).
- Adjustments placeholder `"مثبت برای افزودن ... منفی برای کسر (مثال: 15-)"` is confusing; better explicit add/subtract toggle.
- `frontend/src/app/inventory/layout.tsx:57-66` sub-nav is long and horizontally scrollable; no active `aria-current`.
- `frontend/src/app/inventory/receipts/page.tsx:16` defines `supplierFilter` and uses it at `:49`, but no visible supplier filter control was found in the rendered UI.
- `frontend/src/app/inventory/transactions/page.tsx:119` has a 13-column ledger table with no pagination; action buttons are icon-only at `:299`, `:311`.
- `frontend/src/app/inventory/reports/page.tsx` uses five fixed-layout tables.

**User impact**

- Staff cannot filter receipts by supplier despite the state existing.
- 9–13 column tables are hard to scan and require horizontal scrolling.
- Negative-number entry is error-prone.
- “WAC” and “SKU” are not explained in the UI.

**Recommendation**

- Expose the supplier filter in receipts.
- Add pagination and mobile card views for inventory tables.
- Replace signed quantity input with an explicit “افزودن / کسر” segmented control and absolute quantity.
- Explain WAC/SKU in Persian help text.
- Add active state to inventory sub-nav.

**Technical fix**

- Add a `SupplierFilter` input/select wired to `supplierFilter`.
- Use `DataTable` with mobile cards.
- Use `QuantityAdjustmentInput` with `direction: 'add' | 'subtract'` and `quantity: number`.
- Use `aria-current="page"` in `inventory/layout.tsx`.

**Acceptance criteria**

- Supplier filter is visible and functional.
- Inventory tables are usable on mobile.
- Adjustment direction is explicit and cannot be misread.

---

#### UX-018 — Toast feedback is not appropriate for errors

**Severity:** Medium  
**Areas:** global

**Evidence**

- `frontend/src/components/Toast.tsx:37-63` uses `role="status"` and `aria-live="polite"` for all toast types, including errors.
- All toasts auto-dismiss after 4 seconds, including errors.
- No pause on hover/focus.
- Container uses `fixed bottom-20 md:bottom-6 left-6 ... w-full max-w-sm`; `left-6` plus `w-full` can overflow narrow viewports.
- Toasts are the only error channel in many forms.

**User impact**

- Errors may be missed by screen readers and disappear before users can act.
- Long Persian error messages may be clipped on small screens.
- Users cannot pause a toast to read it.

**Recommendation**

- Use `role="alert"`/`aria-live="assertive"` for errors.
- Keep errors visible longer or until dismissed.
- Pause auto-dismiss on hover/focus.
- Use responsive positioning: `left-4 right-4 sm:left-auto sm:right-6 sm:w-full`.
- Prefer inline field errors for form validation; use toasts for global outcomes.

**Technical fix**

- Split toast rendering by type: error uses `role="alert"`, success/info use `role="status"`.
- Add a `duration` prop: success 4s, error 8s or persistent.
- Add `onMouseEnter`/`onFocus` pause logic.

**Acceptance criteria**

- Errors are announced assertively.
- Errors remain long enough to read and can be dismissed manually.
- Toasts never overflow at 320px width.

---

#### UX-019 — Header shift/logout actions are easy to trigger accidentally

**Severity:** Medium  
**Areas:** header

- `frontend/src/components/Header.tsx:81-98` — shift clock-out happens immediately on click; no confirmation.
- `frontend/src/components/Header.tsx:125-149` — active shift timer has no `aria-live`/label; status dot is color-only.
- Logout is immediate; no confirmation.
- User badge is hidden below `md`, so mobile users may not see who is logged in.

**User impact**

- Accidental clock-out or logout interrupts service.
- Color-only status is inaccessible.
- Mobile users cannot confirm which account is active.

**Recommendation**

- Confirm clock-out and logout, especially when a shift is active.
- Add a text status (“شیفت فعال”) and `aria-live` timer.
- Show a compact user avatar/name on mobile.

**Technical fix**

- Use `ConfirmDialog` for clock-out/logout.
- Add `aria-label` to the shift button and `aria-live="polite"` to the timer.
- Add a mobile user menu with name, role, and logout.

**Acceptance criteria**

- Clock-out and logout require confirmation.
- Shift status is announced in text, not color alone.
- Mobile users can see the active account.

---

#### UX-020 — Accessibility structure is incomplete

**Severity:** Medium  
**Areas:** global

**Evidence**

- No skip link.
- Page headings often start at `<h2>` with no `<h1>`: dashboard `frontend/src/app/page.tsx:341`, orders `:342`, tables `:421`, customers `:245`, reservations `:239`.
- Only 10 `<h1>` elements across route files.
- Custom clickable `<div>`s in `StartSessionModal.tsx:255-262` and `:347-357` are not keyboard accessible.
- Many tab-like controls are plain buttons with no `role="tab"`/`aria-selected`.
- No `aria-busy` for loading regions.
- `globals.css` has a good `:focus-visible` ring and reduced-motion support, but many icon buttons rely on `title`.
- Dark mode relies on global overrides (`globals.css:153-419`); hardcoded light classes may be inconsistent.

**User impact**

- Keyboard users cannot activate clickable divs.
- Screen-reader users cannot navigate by heading reliably.
- Loading states are not announced.
- Dark mode may have contrast inconsistencies.

**Recommendation**

- Add a skip link to `<main id="main-content">`.
- Ensure each page has one `<h1>`.
- Replace clickable divs with `<button>` or `<Link>`.
- Use proper tab semantics.
- Add `aria-busy` to loading regions.
- Audit dark mode with a contrast checker.

**Technical fix**

- Add skip link in `layout.tsx`.
- Create `PageHeader` with `<h1>`.
- Use `Button`/`IconButton` components instead of clickable divs.
- Add `aria-busy={loading}` to table/card containers.

**Acceptance criteria**

- Skip link is the first focusable element.
- Every page has one `<h1>`.
- No clickable `<div>` remains for primary actions.
- Loading regions expose `aria-busy`.

---

#### UX-021 — Basic HTML POS has accessibility and confirmation issues

**Severity:** Medium  
**Areas:** basic POS (`/pos`)

**Evidence**

- `backend/app/api/v1/pos_html.py:917` sets `maximum-scale=1, user-scalable=no`, preventing pinch zoom.
- Native `confirm()` calls at `:1487`, `:1596`, `:2233`, `:2234`, `:2282`, `:2320`, `:2343`, `:2344`.
- Table cards are clickable `<div>`s with `onclick="openTable(...)"` at `:1560`; not keyboard accessible.
- Some labels are not connected: `<label>شروع بازی جدید:</label><select id="startBgId">` at `:1857`, `<label>تعداد نفرات:</label><input id="startPlayers">` at `:1863`, and similar at `:1891-1897`, `:1934`, `:1943`, `:1950`, `:1962`.
- The menu scroll/add-item bug was already documented and fixed in `docs/POS_MENU_UX_BUG_REPORT.md`; the remaining issues are accessibility and confirmation consistency.

**User impact**

- Users with low vision cannot zoom the POS.
- Keyboard users cannot open tables.
- Native confirmations are inconsistent with the main app.
- Screen readers cannot associate several form labels.

**Recommendation**

- Remove `maximum-scale=1` and `user-scalable=no`.
- Replace clickable divs with `<button>` or add `role="button"`, `tabindex="0"`, and keydown handling.
- Connect all labels with `for`/`id`.
- Replace native `confirm()` with the same confirmation pattern or a lightweight POS dialog.

**Technical fix**

- Change viewport to `width=device-width, initial-scale=1`.
- Add a small `posConfirm()` helper using a modal element and a promise.
- Use `<button class="table-card" ...>` instead of `<div onclick>`.
- Add `for` attributes to labels.

**Acceptance criteria**

- POS is zoomable.
- Tables are keyboard operable.
- All POS form fields have labels.
- No native `confirm()` remains in POS.

---

#### UX-022 — Dark mode and hardcoded light classes need verification

**Severity:** Medium  
**Areas:** global

**Evidence**

- `frontend/src/app/globals.css:153-419` contains broad dark-mode overrides.
- Many components still use hardcoded `bg-white`, `text-slate-800`, `border-slate-200` without dark variants, e.g. `frontend/src/app/page.tsx`, `frontend/src/app/orders/page.tsx`, `frontend/src/app/customers/page.tsx`, `frontend/src/app/employees/page.tsx`, `frontend/src/app/shelves/page.tsx`.
- The global override approach can mask missing tokens but may produce inconsistent contrast.

**User impact**

- Some cards, tables, or modals may be unreadable or visually inconsistent in dark mode.
- Hardcoded colors make future theming harder.

**Recommendation**

- Prefer semantic tokens (`bg-[var(--bg-surface)]`, `text-[var(--text-primary)]`) over hardcoded Tailwind colors.
- Run a dark-mode visual regression pass across all major screens.

**Technical fix**

- Define a small set of semantic utility classes or token-backed Tailwind colors.
- Add Playwright screenshots for light/dark at 375/768/1440.

**Acceptance criteria**

- No major screen has unreadable text in dark mode.
- New components use semantic tokens only.

---

### 5.4 Low

#### UX-023 — Search and filter behavior is inconsistent

**Severity:** Low  
**Areas:** global

- Some searches run on Enter/button (`customers`, `boardgames`, `audit`), others on change (`staff-accounts`), and others auto-load on filter change.
- Many search inputs have placeholder only.
- No consistent clear button.

**Recommendation:** standardize on debounced live search with a clear button; keep Enter/button as an optional accelerator.

#### UX-024 — Print/export UX lacks preview and progress detail

**Severity:** Low  
**Areas:** reports, invoices, shopping list, QR catalog

- 12 direct `window.print()` calls.
- Export buttons often show only text progress.
- No print preview step for reports/shopping lists.

**Recommendation:** add a print preview modal with page count and orientation; show progress and success state for exports.

---

## 6. Screen-by-Screen Findings

### 6.1 Shell, Login, and Dashboard

**Shell**

- No skip link; `<main>` has no `id`.
- Header hides the user identity below `md`.
- Shift clock-out and logout are immediate.
- Sidebar active state is exact-match only.
- Mobile bottom nav has 7 tabs and no “More”.

**Login**

- Positive: labels are connected and autocomplete is present (`frontend/src/app/login/page.tsx:72-135`).
- Check error state is inline and persistent, not toast-only.
- Confirm loading state is announced (`aria-busy`).

**Dashboard**

- Table cards have too many equal-weight actions.
- Mobile hides the status legend.
- Search has no label.
- No filtered-result count or empty state.
- Load failures are ignored at `frontend/src/app/page.tsx:275-289`.

### 6.2 Tables and Table Modals

- Table cards duplicate dashboard actions and add more.
- Stop/cancel/delete flows use native confirm.
- Modals (`StartSessionModal`, `TablePlayersModal`, `ChangeGameModal`, `ResumeGameModal`, `TableCafeOrdersModal`, `TableGameServicesModal`, `QrScannerModal`) lack dialog semantics.
- `TablePlayersModal` has many small badges/buttons (`text-[10px]`, `text-[11px]`, `p-1`, `py-1 px-2`) and multiple nested overlays.
- `StartSessionModal` contains clickable divs at `:255-262` and `:347-357`.
- `CheckoutModal` is large and complex; labels in the customer section are not connected (`:1301-1343`).

### 6.3 Orders

- Auto-selects first table (`:116-118`).
- Tiny add/quantity controls (`w-7 h-7`, `w-6 h-6`).
- No product search.
- Cart is small and not sticky on mobile.
- Active orders list has no pagination/filter.
- Tabs lack tab semantics.

### 6.4 Invoices

- Very wide table with many columns and up to 7 icon actions per row.
- No pagination.
- Row checkboxes lack labels.
- English status codes in filter options.
- No clear-filter CTA in empty state.
- Print/export flows are spread across multiple modals (`InvoicePrintModals.tsx`) without dialog semantics.

### 6.5 Reservations

- `phoneSearch` state exists but no visible input.
- No edit flow.
- Per-row status select has no label.
- Delete icon-only.
- No capacity warning.
- Native confirm.

### 6.6 Customers

- Search requires Enter/button.
- Dense table with three action buttons plus delete icon per row.
- No pagination.
- Profile modal lacks dialog semantics/focus trap.
- Empty state has no CTA.

### 6.7 Boardgames and QR Catalog

- Jargon and typo: “Owener”, “Original”, “Many-to-Many”, “is playing: yes/no”.
- Seven filters in one row.
- Icon-only edit/delete.
- QR catalog has no empty/error state when games fail to load; density buttons lack `aria-pressed`.

### 6.8 Inventory

- Items table: 9 columns, unlabeled filters, tiny icon actions, no pagination.
- Receipts: `supplierFilter` state not exposed in UI; WAC jargon; dense line-item form.
- Adjustments: signed quantity input is error-prone; labels not connected.
- Recipes: 10px labels, title-only delete action, dense ingredient rows.
- Shopping list: fixed table layout, 9px badges, title-only edit/delete.
- Transactions: 13-column ledger, no pagination, icon-only actions.
- Reports: fixed table layouts, no mobile fallback.
- Inventory sub-nav is horizontally scrollable and lacks `aria-current`.

### 6.9 Settings

- Long single scroll.
- Mixed save models.
- No section TOC or dirty state.
- Jargon.
- License textarea unlabeled.
- Normal Cafe Mode modal lacks dialog semantics.
- Print template preview controls are title-only.

### 6.10 Reports

- Dense tables, fixed layouts, no empty states.
- Charts have no accessible table alternative.
- Direct `window.print()`.
- Export progress is text-only.

### 6.11 Employees and Staff Accounts

**Employees**

- Six modals, all custom overlays without dialog semantics.
- Native confirm for delete/permanent delete/delete shift.
- Icon-only edit/account/delete actions.
- Tables have no pagination.
- Shift date inputs use placeholders like `1405/08/01` without format hints or date picker.
- Password minimum is 4 characters (`:277`), with no strength or show/hide control.
- Username placeholder is English: `e.g. armin_staff` (`:1190`).
- Load failures ignored at `:91`, `:113`.

**Staff Accounts**

- Search works on change, but other pages require explicit submit.
- Table has three action buttons per row and no pagination.
- History/report/adjust modals lack dialog semantics.
- 10–11px text and small buttons.
- Print report modal has fixed tables and no mobile fallback.

### 6.12 Game Services, Shelves, QR Catalog

**Game Services**

- Table with 8 columns, icon-only edit/pause/delete.
- Native confirm for toggle and permanent delete.
- Modal labels not connected.

**Shelves**

- Drag-and-drop is not keyboard accessible; click-to-move exists but tiny controls (`text-[9px]`) make it hard to discover.
- Many title-only buttons.
- `executeMoveWithShift` (`frontend/src/app/shelves/page.tsx:143`) performs many sequential `api.boardgames.update` calls in the client fallback. A failure mid-sequence can leave shelf positions partially updated.
- No undo for moves.

**Technical suggestion for shelves:** make `/shelves/move-boardgame` the single source of truth and run the shift in one database transaction. Return the updated shelf/position snapshot; use optimistic UI with rollback on error. Do not perform multi-step client-side mutations as the primary path.

### 6.13 Backup and Audit

**Backup**

- Import/wipe is a high-risk operation behind native confirm.
- Server path input is technical for café staff; default to file upload and put server path under “Advanced”.
- `JSON` jargon is repeated.
- Path inputs lack connected labels.

**Audit**

- Clear logs uses native confirm.
- Action filter includes English codes (`START_SESSION`, `CHECKOUT_SESSION`, etc.).
- Search requires Enter/button.
- Table has no pagination or date range filter.
- Load failures ignored at `frontend/src/app/audit/page.tsx:75`.

### 6.14 Basic HTML POS

- Existing menu scroll/add-item bug is documented in `docs/POS_MENU_UX_BUG_REPORT.md` and should be treated as fixed.
- Remaining issues: `user-scalable=no`, native confirm, clickable table divs, unlabeled selects/inputs, and no shared dialog/focus behavior.
- Positive: cart bar uses `role="status"` and `aria-live="polite"`; some category chips use `aria-pressed`.

---

## 7. Cross-Cutting Design System Recommendations

Create a small internal UI kit in `frontend/src/components/ui/`:

| Component | Responsibility |
|---|---|
| `Modal` | Portal, dialog semantics, focus trap, Escape, focus restore, scroll lock, labelled heading |
| `ConfirmDialog` | Promise-based confirmation, danger tone, consequence summary, typed confirmation |
| `IconButton` | Required `aria-label`, 44px hit area, optional tooltip |
| `Button` | Consistent primary/secondary/danger/ghost variants and loading state |
| `FormField` | Label, hint, error, `aria-invalid`, `aria-describedby`, required indicator |
| `AsyncState` | Loading/error/empty/retry wrapper |
| `EmptyState` | Icon, explanation, primary CTA, optional filter reset |
| `ErrorState` | Persistent error message + retry |
| `DataTable` | Desktop table + mobile cards, pagination, sticky header, selection, row action menu |
| `Toast` | Type-aware live region, pause on hover/focus, responsive positioning |
| `FilterBar` | Consistent search/filter layout, clear button, result count |
| `PageHeader` | Single `<h1>`, description, primary actions |
| `DropdownMenu` | Accessible secondary actions for table cards/rows |
| `BottomSheet` | Mobile action sheet and “More” navigation |

### 7.1 Modal contract

- `role="dialog"` or `role="alertdialog"`.
- `aria-modal="true"`.
- `aria-labelledby` points to the visible title.
- Initial focus: first form field or Cancel button.
- Focus trap: Tab/Shift+Tab cycle inside.
- Escape closes topmost dialog.
- Focus returns to trigger.
- Body scroll locked.
- Backdrop click closes only for non-destructive dialogs.

### 7.2 Confirmation contract

- Title states the action.
- Description states the consequence and affected records.
- Confirm button label repeats the action (“حذف دائمی”, “پاک‌سازی لاگ‌ها”).
- Danger tone uses red and is visually separated.
- Typed confirmation for irreversible actions.
- Default focus on Cancel.

### 7.3 Async data contract

Every data screen should render one of:

1. Loading skeleton/spinner with `aria-busy`.
2. Error state with retry.
3. Empty state with explanation and CTA.
4. Data view.

No screen should render “empty” when an error occurred.

### 7.4 DataTable contract

- `columns` with explicit `minWidth`.
- `mobileCard` renderer for < 768px.
- `page`, `pageSize`, and `onPageChange`.
- Sticky header on desktop.
- Accessible selection checkboxes with row-specific labels.
- Row actions: 1 primary visible action + overflow menu.
- Empty state slot.

### 7.5 Typography and touch tokens

- Essential text: minimum 12px; body/actions: 14px.
- Mobile hit area: minimum 44×44px.
- Use semantic tokens instead of hardcoded `slate-*` where possible.
- Do not use `text-slate-400` for essential labels.

### 7.6 Navigation contract

- Mobile: 4–5 primary items + “More” bottom sheet.
- Active matching: prefix-aware.
- `aria-current="page"` on the best match.
- Group links by workflow, not by database module.

---

## 8. Accessibility Checklist (WCAG 2.2 AA)

| Area | Current status | Required action |
|---|---|---|
| Language/direction | Good: `lang="fa"`, `dir="rtl"` | Keep |
| Focus visible | Good: global `:focus-visible` ring | Verify on all custom controls |
| Skip link | Missing | Add skip link to `<main id="main-content">` |
| Headings | Inconsistent; many pages start at `<h2>` | Add one `<h1>` per page |
| Modal semantics | Missing | Use shared `Modal` with `role="dialog"` |
| Keyboard access | Clickable divs in StartSessionModal and POS | Replace with buttons/links |
| Accessible names | Many icon-only buttons rely on `title` | Use `aria-label` via `IconButton` |
| Form labels | Only 8 `htmlFor` | Use `FormField` everywhere |
| Error identification | Toast-only in many forms | Inline errors with `aria-invalid`/`aria-describedby` |
| Target size | Many 24–28px controls | Minimum 44px on mobile |
| Contrast | Needs audit, especially `slate-400` and dark mode | Run contrast checker |
| Live regions | Toast uses polite for errors; loading not announced | Use `role="alert"` for errors, `aria-busy` for loading |
| Zoom | POS disables zoom | Remove `user-scalable=no` |
| Reduced motion | Good | Keep and verify third-party animations |
| Tables | Wide fixed tables, no captions | Add captions/summaries, mobile cards |
| Charts | No text alternative | Add data table alternative |

---

## 9. Mobile / Responsive Checklist

Test at **375px**, **768px**, and **1440px** in both light and dark themes.

- **375px**
  - Bottom nav has 4–5 items + “More”.
  - Table cards show one primary action + overflow menu.
  - Modals fit within viewport and scroll internally.
  - Tables switch to cards or scroll with a visible affordance.
  - Cart is sticky in orders.
  - Touch targets are at least 44px.
  - Toasts do not overflow.
- **768px**
  - Sidebar/bottom nav transition is correct.
  - Two-column forms do not squeeze labels.
  - Modals are not wider than viewport.
- **1440px**
  - Tables use available width without excessive whitespace.
  - Sticky headers work.
  - Print preview matches printed output.
- **RTL/bidi**
  - Numbers, phone numbers, invoice numbers, and paths use `dir="ltr"` where needed.
  - Icons/chevrons are mirrored correctly.
- **Dark mode**
  - No hardcoded white cards with light text.
  - Contrast meets AA.
- **Print**
  - Reports, invoices, receipts, shopping list, and QR sheets do not clip columns.

---

## 10. Technical Implementation Plan

### Phase 0 — Guardrails (1–2 days)

- Add ESLint rules or review checklist for:
  - no native `confirm()`/`alert()`;
  - no icon-only button without `aria-label`;
  - no modal without `role="dialog"`;
  - no `catch {}` around user-visible loads.
- Add a `ui/` folder and document component contracts.
- Add Playwright + axe-core smoke tests for login, dashboard, orders, invoices.

### Phase 1 — Shared primitives and safety (3–5 days)

- Implement `Modal`, `ConfirmDialog`, `IconButton`, `FormField`, `AsyncState`, `EmptyState`, `ErrorState`, `Toast` improvements.
- Replace all 42 frontend `confirm()` calls and 8 POS `confirm()` calls.
- Add typed confirmation for permanent delete, clear logs, backup wipe/import.
- Add skip link, `PageHeader`, and `aria-busy` to major screens.

**Exit criteria:** no native confirm; all modals have dialog semantics; all icon buttons have accessible names; all forms use connected labels.

### Phase 2 — High-traffic workflows (5–8 days)

- Redesign dashboard/table cards with one primary action + overflow menu.
- Rework orders: explicit table selection, product search, sticky cart, larger controls.
- Rework invoices: responsive `DataTable`, pagination, row action menu, accessible selection.
- Rework checkout modal: connected labels, inline validation, focus management.
- Fix mobile bottom nav with “More” sheet and prefix-aware active state.

**Exit criteria:** daily service flows are usable at 375px with one-handed operation; no destructive action is adjacent to primary action.

### Phase 3 — Remaining modules and polish (5–8 days)

- Reservations: visible phone search, edit modal, capacity warning.
- Customers: debounced search, pagination, empty CTA.
- Boardgames: remove jargon/typo, collapse filters on mobile.
- Inventory: supplier filter, pagination, mobile cards, explicit add/subtract input.
- Settings: section TOC, consistent save model, Persian-first copy.
- Reports: accessible chart alternatives, print preview.
- Employees/staff accounts: modal migration, pagination, password UX.
- Shelves: keyboard-accessible move flow and transactional server move.
- Backup/audit: safer import/wipe flow and plain Persian labels.
- Dark-mode and print visual regression pass.

---

## 11. QA and Test Plan

### Automated

- **Playwright smoke:** login, dashboard load, open table, start session, add order, checkout, invoice list.
- **Playwright keyboard:** Tab order, modal focus trap, Escape close, focus restoration, skip link.
- **axe-core:** run on every route in light/dark at 375/768/1440.
- **Visual regression:** screenshots for dashboard, tables, orders, invoices, settings, inventory, reports.
- **API failure simulation:** intercept requests and assert `ErrorState` + retry, not empty state.
- **Print/PDF:** snapshot print output for invoice, receipt, report, shopping list, QR sheet.

### Manual

- One-handed phone test at 375px.
- Tablet test at 768px with touch.
- Screen-reader pass (VoiceOver on macOS/iOS) for modal, form, table, and toast.
- Low-end Android/WebView performance check for orders and POS.
- Real thermal printer test for 58mm/80mm receipts.
- Dark-mode contrast spot check.
- RTL/bidi check for phone numbers, invoice numbers, paths, and currency.

### Suggested test matrix

| Flow | 375 | 768 | 1440 | Keyboard | Screen reader | Dark | Print |
|---|---:|---:|---:|---:|---:|---:|---:|
| Login | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Dashboard/table cards | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Start session modal | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Orders + sticky cart | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Checkout + receipt | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Invoices table | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Inventory tables | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Settings | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Reports/charts | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| POS HTML | ✓ | ✓ | ✓ | ✓ | ✓ | — | ✓ |

---

## 12. Open Questions / Runtime Verification Needed

1. **Real device mix:** Which tablets/phones are used in the café? This determines minimum target sizes and whether horizontal table scroll is acceptable.
2. **Printer setup:** Which receipt widths (58mm/80mm) and printers are in production? Print previews need real-device verification.
3. **Role permissions:** Are inventory and settings intentionally super-admin-only? The mobile “More” sheet must reflect actual permissions.
4. **Offline/network conditions:** Does the café have unstable Wi-Fi? If yes, optimistic UI and retry/queue behavior become more important.
5. **Browser support:** Is the POS used in an embedded WebView? Native dialogs and `confirm()` behavior differ there.
6. **Data volume:** How many invoices/orders/transactions are expected? Pagination and server-side filtering should be sized accordingly.
7. **Dark mode usage:** Is dark mode used in the café? If yes, prioritize the token audit.
8. **Accessibility target:** Is WCAG 2.2 AA a formal requirement? If yes, add automated axe checks to CI.

---

## 13. Appendix — Evidence Index

### Global shell

- `frontend/src/app/layout.tsx` — shell, `<main>`, no skip link.
- `frontend/src/components/Header.tsx:81-98` — shift toggle; `:125-149` — user badge/timer.
- `frontend/src/components/Sidebar.tsx:93`, `:129`, `:159` — exact-match active state.
- `frontend/src/components/MobileBottomNav.tsx:22-38`, `:48` — limited mobile nav and exact-match active state.
- `frontend/src/components/Toast.tsx:37-63` — toast live region and positioning.
- `frontend/src/app/globals.css` — focus ring, reduced motion, dark overrides, print styles.

### Dashboard and tables

- `frontend/src/app/page.tsx:195`, `:211`, `:214` — native confirm.
- `frontend/src/app/page.tsx:275-289` — ignored load errors.
- `frontend/src/app/page.tsx:459-474` — mobile-hidden legend.
- `frontend/src/app/page.tsx:478-550` — filter bar and unlabeled search.
- `frontend/src/app/page.tsx:716-758`, `:764-830`, `:841-943` — action-heavy table cards.
- `frontend/src/app/tables/page.tsx:227`, `:342`, `:372`, `:389` — native confirm.
- `frontend/src/app/tables/page.tsx:777-854`, `:908-975` — table card actions.

### Orders and checkout

- `frontend/src/app/orders/page.tsx:116-118` — auto-select first table.
- `frontend/src/app/orders/page.tsx:322-425` — product cards and tiny add button.
- `frontend/src/app/orders/page.tsx:486-537` — cart area.
- `frontend/src/app/orders/page.tsx:542-624` — active orders and tiny quantity controls.
- `frontend/src/components/StartSessionModal.tsx:145-160` — modal overlay; `:255-262`, `:347-357` — clickable divs.
- `frontend/src/components/CheckoutModal.tsx:952-974` — modal overlay; `:1301-1343` — unlabeled customer form.

### Invoices

- `frontend/src/app/invoices/page.tsx:1287`, `:1298`, `:1309` — native confirm.
- `frontend/src/app/invoices/page.tsx:1623-1627` — English status codes.
- `frontend/src/app/invoices/page.tsx:1762-1968` — wide table and icon actions.
- `frontend/src/components/invoices/InvoicePrintModals.tsx:92`, `:296`, `:593` — print modals.

### Reservations, customers, boardgames

- `frontend/src/app/reservations/page.tsx:103`, `:128` — hidden `phoneSearch`.
- `frontend/src/app/reservations/page.tsx:224` — native confirm.
- `frontend/src/app/customers/page.tsx:268-300` — explicit search.
- `frontend/src/app/customers/page.tsx:400-533` — profile modal.
- `frontend/src/app/boardgames/page.tsx:338`, `:478`, `:617`, `:677`, `:789` — jargon/typo.
- `frontend/src/app/boardgames/page.tsx:633-647` — icon actions.

### Inventory

- `frontend/src/app/inventory/items/page.tsx:172`, `:185` — native confirm.
- `frontend/src/app/inventory/items/page.tsx:218-291` — filters.
- `frontend/src/app/inventory/items/page.tsx:293-420` — 9-column table.
- `frontend/src/app/inventory/receipts/page.tsx:16`, `:49` — hidden supplier filter state.
- `frontend/src/app/inventory/receipts/page.tsx:68` — native confirm.
- `frontend/src/app/inventory/adjustments/page.tsx:118` — ignored item load error.
- `frontend/src/app/inventory/transactions/page.tsx:119`, `:212-315` — 13-column ledger.
- `frontend/src/app/inventory/reports/page.tsx:424`, `:490`, `:558`, `:612`, `:670` — fixed tables.
- `frontend/src/app/inventory/layout.tsx:57-66` — sub-nav.

### Settings, reports, admin

- `frontend/src/app/settings/page.tsx:408`, `:492`, `:645` — native confirm.
- `frontend/src/app/settings/page.tsx:693-940` — long settings scroll.
- `frontend/src/app/settings/page.tsx:907-926` — immediate currency save.
- `frontend/src/components/LicenseSettingsSection.tsx:168-214` — unlabeled textarea.
- `frontend/src/app/reports/page.tsx:251` — direct print; `:617`, `:746`, `:829` — fixed tables.
- `frontend/src/app/employees/page.tsx:91`, `:113` — ignored load errors; `:167`, `:197`, `:357` — native confirm; `:635-649` — icon actions.
- `frontend/src/app/staff-accounts/page.tsx:298`, `:305`, `:313` — small action buttons.
- `frontend/src/app/game-services/page.tsx:134`, `:152` — native confirm; `:300-330` — icon actions.
- `frontend/src/app/shelves/page.tsx:143` — client-side multi-step move; `:879`, `:901`, `:924`, `:928` — tiny controls.
- `frontend/src/app/backup/page.tsx:96`, `:124` — native confirm; `:315`, `:445` — unlabeled path inputs.
- `frontend/src/app/audit/page.tsx:45` — native confirm; `:75` — ignored load error.

### Basic POS

- `backend/app/api/v1/pos_html.py:917` — `user-scalable=no`.
- `backend/app/api/v1/pos_html.py:1487`, `:1596`, `:2233`, `:2234`, `:2282`, `:2320`, `:2343`, `:2344` — native confirm.
- `backend/app/api/v1/pos_html.py:1560` — clickable table div.
- `backend/app/api/v1/pos_html.py:1857`, `:1863`, `:1891-1897`, `:1934`, `:1943`, `:1950`, `:1962` — unconnected labels.
- `docs/POS_MENU_UX_BUG_REPORT.md` — previously fixed menu scroll/add-item feedback issue.

---

## 14. Recommended First Sprint

If only one sprint is available, do these in order:

1. Add `Modal` + `ConfirmDialog` and migrate destructive flows first.
2. Replace native `confirm()` in dashboard, tables, invoices, inventory, employees, backup, audit, and POS.
3. Add `IconButton` and fix all icon-only actions.
4. Add `AsyncState`/`ErrorState` to dashboard, orders, customers, reservations, boardgames, inventory, and audit.
5. Redesign table cards to one primary action + overflow menu.
6. Fix orders table selection, product search, and sticky mobile cart.
7. Convert invoices to a responsive `DataTable` with pagination and accessible selection.
8. Add mobile “More” navigation and prefix-aware active states.

This sequence removes the highest data-loss and accessibility risks while improving the daily workflows staff touch most often.
