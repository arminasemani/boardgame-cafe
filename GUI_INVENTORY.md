# GUI Inventory — Boardgame Café Management

> **Status: Phase-1 checkpoint.** The project contains ~43,000 lines of GUI code
> across 26 route files and 26 shared components (well over 200 interactive
> elements). Per the audit method, this document fully covers **Phase 1 + the
> screen map + global chrome + the Login screen + the complete main Dashboard
> screen (`src/app/page.tsx`, 1,246 lines, including its inline modals)** as the
> format sample. The remaining screens and the 6 imported dashboard dialog
> components are listed in the screen map and are **pending confirmation before
> enumeration**. See §9 for the exact remaining scope.

---

## 1. Overview

| Item | Value | Evidence |
|---|---|---|
| Framework | **Next.js 14.2.35** (App Router), **React 18.3.1**, **TypeScript 5.9.3** | `frontend/package.json:13-20` |
| Styling | **Tailwind CSS 3.4.19** + PostCSS + hand-written `globals.css` | `frontend/package.json:23-27`, `frontend/tailwind.config.js:1`, `frontend/src/app/globals.css:1-3` |
| Font | **Vazirmatn** variable, self-hosted TTF via `next/font/local` | `frontend/src/app/layout.tsx:13-22`, `frontend/src/fonts/Vazirmatn-Variable.ttf` |
| Direction / locale | RTL Persian (`lang="fa" dir="rtl"`), **no i18n library** — all strings hardcoded | `frontend/src/app/layout.tsx:35`, `frontend/src/app/globals.css:88-91` |
| Backend | FastAPI + SQLAlchemy (Python), REST at `${NEXT_PUBLIC_API_URL}/api/v1` | `backend/requirements.txt`, `frontend/src/lib/api.ts:4-22` |
| Build system | npm (`next dev` / `next build` / `next start`) | `frontend/package.json:7-12` |
| App type | Single-page React app; one root layout wraps every route | `frontend/src/app/layout.tsx:29-67` |

### Architecture summary

- **Root shell** (`src/app/layout.tsx`) mounts `SettingsProvider` → `Header` →
  (`Sidebar` + `<main><AppGuard>{children}</AppGuard></main>`) →
  `MobileBottomNav` → `ToastContainer`. Every route renders inside `AppGuard`.
- **Routing** is file-system based (Next App Router). Each folder under
  `src/app/` is a screen; `src/app/inventory/layout.tsx` adds a nested
  sub-navigation shell for the inventory module.
- **State** is local React state per page plus two cross-cutting providers:
  `SettingsProvider` (settings/currency/normal-cafe-mode cache,
  `src/components/SettingsProvider.tsx`) and localStorage-based auth
  (`src/lib/auth.ts`). Cross-tab sync uses custom window events
  (`auth_updated`, `cafe_name_updated`, `currency_mode_updated`).
- **Modals** are conditionally-rendered React components (no portal library);
  heavy dialogs are `next/dynamic` imported in `src/app/page.tsx:20-25`.
- **Icons** are **emoji glyphs** inline in JSX (no icon library, no image
  assets). Only dynamic QR SVGs are rendered as `<img>` from API data URLs.

### How to run

- Full stack (Docker): `./start.sh` (build + up), `./start.sh --logs`,
  `./start.sh --stop` — frontend at `http://localhost:3000` (`README.md:249-259`).
- Local dev: backend `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`
  (`README.md:285`), frontend `npm run dev` in `frontend/` (`README.md:290`).
- One-shot local: `./run-local.sh` (`README.md:270`).
- Lint/build: `npm run lint`, `npm run build` (`README.md:374-375`).

---

## 2. Screen / view map

All screens share the root shell. "Dialogs" are overlays, not routes.

### Global chrome (every route)

| Component | File | Role |
|---|---|---|
| Root layout | `src/app/layout.tsx` | `<html dir=rtl>`, font, theme bootstrap, providers |
| Header | `src/components/Header.tsx` | Brand, cafe name, shift clock, theme toggle, user badge, logout |
| Sidebar | `src/components/Sidebar.tsx` | Desktop left nav (3 sections) |
| MobileBottomNav | `src/components/MobileBottomNav.tsx` | Mobile bottom tab bar |
| ThemeToggle | `src/components/ThemeToggle.tsx` | Dark/light switch |
| ToastContainer | `src/components/Toast.tsx` | Global toast stack + `showToast()` |
| AppGuard | `src/components/AppGuard.tsx` | License gate + role/route guards |
| SettingsProvider | `src/components/SettingsProvider.tsx` | Settings/currency/cafe-mode context |

### Routes (screens)

| Route | File | Screen title | Status |
|---|---|---|---|
| `/login` | `src/app/login/page.tsx` | ورود به سامانه کافه بردگیم | **Documented** |
| `/` | `src/app/page.tsx` | داشبورد زنده {cafeName} | **Documented** |
| `/tables` | `src/app/tables/page.tsx` | مدیریت بصری میزهای کافه | Pending |
| `/boardgames` | `src/app/boardgames/page.tsx` | آرشیو و انبار بردگیم‌ها | Pending |
| `/boardgames/qr-catalog` | `src/app/boardgames/qr-catalog/page.tsx` | کاتالوگ برچسب‌های QR بردگیم‌ها | Pending |
| `/game-services` | `src/app/game-services/page.tsx` | (خدمات بردگیم) | Pending |
| `/shelves` | `src/app/shelves/page.tsx` | قفسه‌ها و مدیریت موقعیت فیزیکی بازی‌ها | Pending |
| `/orders` | `src/app/orders/page.tsx` | سفارشات کافه و مدیریت منو | Pending |
| `/invoices` | `src/app/invoices/page.tsx` | مدیریت فاکتورها و تسویه‌ها | Pending |
| `/reservations` | `src/app/reservations/page.tsx` | سامانه رزرواسیون میز و بردگیم | Pending |
| `/customers` | `src/app/customers/page.tsx` | باشگاه مشتریان و سامانه CRM | Pending |
| `/employees` | `src/app/employees/page.tsx` | مدیریت پرسنل و سامانه حضور و غیاب | Pending |
| `/staff-accounts` | `src/app/staff-accounts/page.tsx` | (حساب پرسنلی) | Pending |
| `/reports` | `src/app/reports/page.tsx` | گزارش‌های تحلیلی و آماری کافه | Pending |
| `/backup` | `src/app/backup/page.tsx` | (پشتیبان‌گیری و بازیابی) | Pending |
| `/settings` | `src/app/settings/page.tsx` | تنظیمات کلی سیستم | Pending |
| `/audit` | `src/app/audit/page.tsx` | لاگ وقایع و ردگیری عملیات (Audit Log) | Pending |
| `/inventory` | `src/app/inventory/page.tsx` | (داشبورد انبار) | Pending |
| `/inventory/items` | `src/app/inventory/items/page.tsx` | (اقلام و موجودی) | Pending |
| `/inventory/items/[id]` | `src/app/inventory/items/[id]/page.tsx` | (جزئیات قلم) | Pending |
| `/inventory/receipts` | `src/app/inventory/receipts/page.tsx` | (فاکتورهای خرید) | Pending |
| `/inventory/adjustments` | `src/app/inventory/adjustments/page.tsx` | (تعدیل دستی) | Pending |
| `/inventory/recipes` | `src/app/inventory/recipes/page.tsx` | (رسپی‌ها) | Pending |
| `/inventory/shopping-list` | `src/app/inventory/shopping-list/page.tsx` | (لیست خرید) | Pending |
| `/inventory/reports` | `src/app/inventory/reports/page.tsx` | (گزارشات و کاردکس) | Pending |
| `/inventory/transactions` | `src/app/inventory/transactions/page.tsx` | (دفتر کل گردش) | Pending |

Inventory sub-nav shell: `src/app/inventory/layout.tsx:57-66` (tab list),
rendered `:94-114`; access gate `:33-55`.

### Dialog components (overlays, shared)

| Dialog | File | Opened from |
|---|---|---|
| StartSessionModal | `src/components/StartSessionModal.tsx` | Dashboard `page.tsx:951` |
| ResumeGameModal | `src/components/ResumeGameModal.tsx` | Dashboard `page.tsx:965` |
| CheckoutModal | `src/components/CheckoutModal.tsx` | Dashboard `page.tsx:1057` |
| QrScannerModal | `src/components/QrScannerModal.tsx` | Dashboard `page.tsx:995` |
| TableCafeOrdersModal | `src/components/TableCafeOrdersModal.tsx` | Dashboard `page.tsx:976` |
| TableGameServicesModal | `src/components/TableGameServicesModal.tsx` | Dashboard `page.tsx:986` |
| TablePlayersModal | `src/components/TablePlayersModal.tsx` | tables/other |
| ChangeGameModal | `src/components/ChangeGameModal.tsx` | tables/other |
| SettingsModals | `src/components/settings/SettingsModals.tsx` | settings page |
| InvoicePrintModals | `src/components/invoices/InvoicePrintModals.tsx` | invoices page |
| ShamsiDateFilter / ShamsiDateTimePicker | `src/components/ShamsiDateFilter.tsx`, `ShamsiDateTimePicker.tsx` | various filters |

---

## 3. Master element tables

### 3.1 Global chrome — Header (`src/components/Header.tsx`)

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `header` | `<header>` bar | root layout | `Header.tsx:106` | `Header.tsx:106` | — | inline `:106`, dark override `globals.css:412-415` | — | sticky top-0 z-30 | shown on all routes |
| brand icon | div (emoji) | header | `Header.tsx:109-111` | same | `🎲` / `☕` | inline `:109` | — | `normalCafeMode` | emoji switches by mode |
| cafe name | `<h1>` | header | `Header.tsx:113-115` | same | `{cafeName}` | inline `:113` | — | `cafeName` (`:21`, set `:30-34,64-66`) | from localStorage/`settings.cafe_name` |
| subtitle | `<p>` | header | `Header.tsx:116-118` | same | `سامانه جامع مدیریت و هوشمندسازی کافه بازی` / `سامانه جامع مدیریت کافه` | inline `:116` | — | `normalCafeMode` | hidden on `<sm` |
| `toggleShift` button | Button | header | `Header.tsx:126-149` | same | `ثبت ورود شیفت` / `شیفت فعال:` + timer | inline `:129-133` | `onClick={toggleShift}` `:127`; handler `:81-98` | `shiftStatus`, `loadingShift` | only if `shiftStatus` truthy (`:125`) |
| shift status dot | span | shift button | `Header.tsx:136-140` | same | — | inline `:137-139` | — | `is_clocked_in` | pulse when clocked in |
| shift LiveTimer | LiveTimer | shift button | `Header.tsx:144` | `LiveTimer.tsx:12` | live HH:MM | `:144` `showSeconds={false}` | internal interval | `shiftStatus.active_shift.start_time` | — |
| `ThemeToggle` | ThemeToggle | header | `Header.tsx:153` | `ThemeToggle.tsx:41` | see 3.4 | — | see 3.4 | — | — |
| user badge | div | header | `Header.tsx:157-165` | same | name + role | inline `:157-163` | — | `user` (`getStoredUser`) | hidden `<md`; only if `user` |
| avatar | span | user badge | `Header.tsx:158-160` | same | first initial / `👤` | inline `:158` | — | `user.full_name` | — |
| role label | div | user badge | `Header.tsx:163` | same | `getRoleLabel(user.role)` | inline `:163` | — | `user.role` | `auth.ts:108` |
| logout button | Button | header | `Header.tsx:169-179` | same | `خروج` | inline `:171` | `onClick={handleLogout}` `:170`; handler `:100-103` | — | `aria-label` `:173`; clears auth → `/login` |

### 3.2 Global chrome — Sidebar (`src/components/Sidebar.tsx`)

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `aside` nav | `<aside>` | root layout | `Sidebar.tsx:67-70` | same | — | inline `:69`; dark `globals.css:416-419` | — | `aria-label="منوی ناوبری اصلی"` `:68` | hidden `<lg` |
| section label "روزمره" | div | aside | `Sidebar.tsx:73-75` | same | `عملیات روزمره کافه` | inline `:73` | — | — | — |
| main nav items | Link ×N | aside | data `:26-37` | map `:77-94` | labels per item | inline `:84-88` | `href` nav | `pathname` active (`:78`) | filtered by role/mode `:39-44` |
| inventory section | div | aside | `Sidebar.tsx:99-128` | same | `انبارداری و مواد اولیه` + badge `مدیرکل` | inline `:101-106` | — | `isSuper` (`:22`) | super-admin only |
| inventory nav items | Link ×8 | aside | data `:46-55` | map `:108-125` | per item | inline `:115-119` | `href` | active `:109` | — |
| admin section | div | aside | `Sidebar.tsx:130-156` | same | `مدیریت و گزارشات` | inline `:132-134` | — | `isMgmt` (`:21`) | management roles |
| admin nav items | Link ×N | aside | data `:57-64` | map `:136-153` | per item | inline `:143-147` | `href` | active `:137` | `/settings` only if `isSuper` (`:62`) |
| quick-help card | div | aside | `Sidebar.tsx:159-166` | same | `راهنمای سریع پرسنل:` + tip | inline `:160-164` | — | `normalCafeMode` | — |

### 3.3 Global chrome — MobileBottomNav (`src/components/MobileBottomNav.tsx`)

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `nav` | `<nav>` | root layout | `MobileBottomNav.tsx:41-44` | same | — | inline `:43` | — | `aria-label` `:42` | hidden `lg+` |
| tab items | Link ×N | nav | data `:22-30`, salon `:32-38` | map `:45-62` | icon + label | inline `:52-56` | `href` | `pathname` active `:46` | role/mode filtered `:38` |

### 3.4 Global chrome — ThemeToggle (`src/components/ThemeToggle.tsx`)

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| theme button | Button | header | `ThemeToggle.tsx:41-55` | same | `روشن`/`تاریک` + `☀️`/`🌙` | inline `:45-53` | `onClick={toggleTheme}` `:43`; handler `:22-32` | `isDark`, `mounted` | `aria-pressed` `:44`; skeleton `:36` pre-mount; persists `localStorage.theme` |

### 3.5 Global chrome — Toast (`src/components/Toast.tsx`)

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `toast-container` | div | root layout | `Toast.tsx:37-41` | same | — | inline `:41` | — | `role=status`, `aria-live` | returns null when empty `:34` |
| toast item | div | container | `Toast.tsx:44-63` | same | `{t.message}` | inline `:46-52` (type-colored) | auto-dismiss 4s `:25-27` | `toasts[]` | — |
| close button | Button | toast | `Toast.tsx:55-62` | same | `✕` | inline `:58` | `onClick` remove `:57` | — | `aria-label="بستن اعلان"` |
| `showToast()` | function | — | `Toast.tsx:13-17` | — | — | — | — | `(message,type)` | global singleton listener `:11` |

### 3.6 Global chrome — AppGuard (`src/components/AppGuard.tsx`)

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| license loading spinner | div | AppGuard | `AppGuard.tsx:113-121` | same | `در حال بررسی وضعیت لایسنس سامانه...` | inline `:115-118` | — | `loadingLicense` | shown while fetching |
| license gate card | div | AppGuard | `AppGuard.tsx:131-237` | same | `دسترسی به سامانه محدود شده است` | inline `:131-148` | — | `license` invalid+enforced `:125` | blocks app |
| installation-id copy btn | Button | gate card | `AppGuard.tsx:154-161` | same | `{license.installation_id} 📋` | inline `:157` | `onClick={copyInstallationId}` `:156`; handler `:97-105` | `license.installation_id` | — |
| expiry / customer / days | spans | gate card | `AppGuard.tsx:163-182` | same | `تاریخ انقضا:` / `دارنده لایسنس:` / `روز باقی‌مانده:` | inline `:164-181` | — | `license` fields | conditional `:163,171` |
| login CTA (no user) | Link | gate card | `AppGuard.tsx:188-193` | same | `ورود مدیر سیستم` | inline `:190` | `href=/login` | `!user` | — |
| activation form | `<form>` | gate card | `AppGuard.tsx:196-231` | same | `ثبت / تمدید لایسنس جدید` | inline `:196-230` | `onSubmit={handleActivate}` `:196`; handler `:62-84` | `licenseInput`, `activating`, `activateError` | super-admin only `:195` |
| license file picker | label+input file | form | `AppGuard.tsx:201-209` | same | `انتخاب فایل لایسنس (.lic)` | inline `:201-207` | `onChange={handleFileUpload}` `:206`; handler `:86-95` | — | input hidden |
| license textarea | TextArea | form | `AppGuard.tsx:211-218` | same | placeholder `BGC1.eyJjdXN0b21lcl9pZCI6...` | inline `:217` | `onChange` `:215` | `licenseInput` | `dir=ltr` |
| activate error | div | form | `AppGuard.tsx:219-223` | same | `{activateError}` | inline `:220` | — | `activateError` | conditional |
| activate submit | Button | form | `AppGuard.tsx:224-230` | same | `فعال‌سازی / تمدید لایسنس` | inline `:227` | submit | `activating` | disabled while activating |
| non-admin note | div | gate card | `AppGuard.tsx:233-235` | same | `تنها مدیر کل ...` | inline `:233` | — | — | — |
| salon-route guard card | div | AppGuard | `AppGuard.tsx:243-270` | same | `عدم دسترسی به این بخش` | inline `:244-268` | — | `isSalonRole && !canAccessRoute` `:242` | links `:256-267` |
| settings guard card | div | AppGuard | `AppGuard.tsx:275-295` | same | `عدم دسترسی به تنظیمات باشگاه و سیستم` | inline `:276-294` | — | non-super on `/settings` `:274` | link `:287-292` |
| normal-cafe guard card | div | AppGuard | `AppGuard.tsx:300-320` | same | `این صفحه در حالت کافه نرمال غیرفعال است` | inline `:301-319` | — | `normalCafeMode && blocked` `:299` | link `:312-317` |

### 3.7 Login screen (`src/app/login/page.tsx`)

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| page container | div | main | `login/page.tsx:56` | same | — | inline `:56` | — | — | centered card |
| logo | div (emoji) | card | `login/page.tsx:60-62` | same | `🎲` | inline `:60` | — | — | — |
| title | `<h1>` | card | `login/page.tsx:63-65` | same | `ورود به سامانه کافه بردگیم` | inline `:63` | — | — | — |
| subtitle | `<p>` | card | `login/page.tsx:66-68` | same | `مدیریت هوشمند میزها، بازی‌ها، سفارشات و باشگاه مشتریان` | inline `:66` | — | — | — |
| login form | `<form>` | card | `login/page.tsx:72` | same | — | inline `:72` | `onSubmit={handleSubmit}` `:72`; handler `:50-53` | `username`,`password`,`loading` | `noValidate` |
| username label | `<label>` | form | `login/page.tsx:74-76` | same | `نام کاربری` | inline `:74` | — | `htmlFor=login-username` | — |
| `login-username` | TextInput | form | `login/page.tsx:77-92` | same | placeholder `admin` | inline `:91` | `onChange` `:89` | `username` | `dir=ltr`, `autoComplete=username` |
| password label | `<label>` | form | `login/page.tsx:96-98` | same | `رمز عبور` | inline `:96` | — | `htmlFor=login-password` | — |
| `login-password` | PasswordInput | form | `login/page.tsx:100-115` | same | placeholder `••••••••` | inline `:114` | `onChange` `:112` | `password`, `showPassword` | type toggles `:103` |
| show/hide password | Button | form | `login/page.tsx:116-124` | same | `👁️`/`🙈` | inline `:119` | `onClick` toggle `:118` | `showPassword` | `aria-label` `:120` |
| submit | Button | form | `login/page.tsx:128-134` | same | `ورود به داشبورد مدیریت` / `در حال بررسی اعتبار...` | inline `:131` | submit | `loading` | disabled while loading |

### 3.8 Dashboard screen (`src/app/page.tsx`)

Handlers (all in `src/app/page.tsx`): `executeProvisionalPrint` `:54`,
`handlePrintProvisionalInvoice` `:72`, `handleOccupyNonBoardgame` `:97`,
`openTransferModal` `:122`, `handleConfirmTransfer` `:134`,
`handleResumeGame` `:165`, `handleAssignNonBoardgameCustomer` `:180`,
`handleStopGame` `:194`, `handleCancelSession` `:207`, `handleGameScanned` `:234`,
`handleSelectTableForScannedGame` `:248`, `loadData` `:269`.

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| welcome card | div | page | `page.tsx:339-364` | same | `داشبورد زنده {cafeName}` + `وضعیت لحظه‌ای میزها...` | inline `:339-342` | — | `cafeName` | — |
| link "ثبت سفارش کافه" | Link | welcome card | `page.tsx:345-350` | same | `☕ ثبت سفارش کافه` | inline `:347` | `href=/orders` | — | — |
| link "ثبت رزرو جدید" | Link | welcome card | `page.tsx:351-356` | same | `📅 ثبت رزرو جدید` | inline `:353` | `href=/reservations` | — | — |
| link "عضویت مشتری" | Link | welcome card | `page.tsx:357-362` | same | `➕ عضویت مشتری` | inline `:359` | `href=/customers` | — | — |
| KPI grid | div | page | `page.tsx:367-400` | same | — | inline `:367` | — | `kpis[]` (`:304-334`) | 2–6 cols responsive |
| KPI card (×N) | div | KPI grid | `page.tsx:369-398` | map `:368` | label / value / sub | inline `:371-374` | — | `kpi.label,val,total,icon,sub,isCurrency,highlight` | highlight styling `:373` |
| sales breakdown bar | div | page | `page.tsx:403-439` | same | `تحلیل مالی فروش و سهم تیم بردگیم امروز` / `خلاصه فروش امروز` | inline `:404-413` | — | `!isSalon && !normalCafeMode` | — |
| team-share box | div | bar | `page.tsx:416-437` | same | `دریافتی تیم بردگیم:` + rates | inline `:417-428` | — | `isAdmin`, `cafeRate`, `gameRate` | — |
| settings gear link | Link | team-share box | `page.tsx:429-435` | same | `⚙️` | inline `:431` | `href=/settings` | — | title `:432` |
| tables heading | `<h3>` | page | `page.tsx:445` | same | `چیدمان سالن و وضعیت میزها` | inline `:445` | — | — | — |
| table count badge | span | heading row | `page.tsx:446-448` | same | `{n} میز` | inline `:446` | — | `tables.length` | — |
| QR start button | Button | heading row | `page.tsx:452-457` | same | `📷 شروع بازی با اسکن QR` | inline `:454` | `onClick` `:453` → `setQuickQrOpen(true)` | `!normalCafeMode` | opens QrScannerModal |
| status legend | div | heading row | `page.tsx:459-474` | same | `خالی` / `بازی فعال` / `غیر بردگیم`/`میز فعال` / `رزرو` | inline `:459-473` | — | `normalCafeMode` | hidden `<md` |
| group tab "همه میزها" | Button | tabs bar | `page.tsx:481-491` | same | `همه میزها ({n})` | inline `:484-488` | `onClick` `:483` → `setActiveGroupTab('ALL')` | `activeGroupTab` | — |
| group tab "میزهای مشغول" | Button | tabs bar | `page.tsx:493-503` | same | `میزهای مشغول ({n})` | inline `:496-500` | `onClick` `:495` | `activeGroupTab` | — |
| group tab (per group) | Button ×N | tabs bar | `page.tsx:505-521` | map `:505` | `{grp.name} ({n})` | inline `:512-516` | `onClick` `:511` | `tableGroups` | dynamic |
| group tab "بدون دسته‌بندی" | Button | tabs bar | `page.tsx:523-535` | same | `بدون دسته‌بندی ({n})` | inline `:527-531` | `onClick` `:526` | `tables.some(!group_id)` | conditional |
| `tableSearch` | TextInput | tabs bar | `page.tsx:539-545` | same | placeholder `جستجوی میز، مشتری یا بازی...` | inline `:544` | `onChange` `:542` | `tableSearch` | filters grid `:562-573` |
| total tables text | div | tabs bar | `page.tsx:546-548` | same | `تعداد کل میزها: {n}` | inline `:546` | — | `tables.length` | — |
| loading text | div | page | `page.tsx:552-553` | same | `در حال بارگذاری میزها...` | inline `:553` | — | `loading` | — |
| table grid | div | page | `page.tsx:555-946` | same | — | inline `:555` | — | `tables` filtered `:556-575` | 1–4 cols |
| table card (×N) | div | grid | `page.tsx:599-612` | map `:576` | — | inline `:602-612` | — | `effectiveStatus`, `isOccupied`, `isNonBoardgame`, alert flags | `data-reservation-alert` `:601`; warning anim `globals.css:440-457` |
| table number badge | span | card header | `page.tsx:618-620` | same | `{table_number}` | inline `:618` | — | `t.table_number` | — |
| table name | span | card header | `page.tsx:622-629` | same | `{name} (میز {n})` / `میز شماره {n}` | inline `:622-628` | — | `t.name`, `t.group_name` | group badge `:624-628` |
| capacity | div | card header | `page.tsx:630-632` | same | `ظرفیت {n} نفر` | inline `:630` | — | `t.capacity` | — |
| status badge | span | card header | `page.tsx:635-640` | same | `{statusCfg.label}` | `utils.ts:202` + inline `:636` | — | `statusCfg` (`getTableStatusConfig` `utils.ts:190`) | — |
| reservation alert banner | div | card | `page.tsx:644-661` | same | `⏰ رزرو {customer} ({n} نفر)` + countdown | inline `:646-655` | — | `inAlertWindow`, `upRes`, `liveMinsUntil` | conditional |
| occupied details box | div | card | `page.tsx:664-761` | same | `بردگیم:` / `بازیکنان:` / `مشتری:` / `زمان گذشته:` | inline `:665-693` | — | `isOccupied` | — |
| occupied LiveTimer | LiveTimer | occupied box | `page.tsx:689-692` | `LiveTimer.tsx:12` | live | `:691` | interval | `t.session_start_time` | — |
| unpaid orders line (occupied) | div | occupied box | `page.tsx:695-700` | same | `سفارشات باز کافه:` | inline `:696` | — | `t.unpaid_orders_count` | conditional |
| stopped-game notice | div | occupied box | `page.tsx:701-705` | same | `⏹ بازی متوقف‌شده (در انتظار تسویه نهایی)` | inline `:702` | — | `t.is_game_stopped` | — |
| services line | div | occupied box | `page.tsx:708-713` | same | `خدمات مافیا/ایونت:` | inline `:709` | — | `t.game_services_count` | — |
| quick btn "خدمات" | Button | occupied box | `page.tsx:716-723` | same | `🎭 خدمات` | inline `:719` | `onClick` `:718` → `setGameServicesModalTable(t)` | — | title `:720` |
| quick btn "کافه" | Button | occupied box | `page.tsx:724-731` | same | `☕ کافه ({n})` | inline `:727` | `onClick` `:726` | `t.unpaid_orders_count` | — |
| quick btn "انتقال" | Button | occupied box | `page.tsx:732-739` | same | `🔄 انتقال` | inline `:735` | `onClick` `:734` → `openTransferModal(t)` | — | — |
| quick btn "توقف"/"ادامه بازی" | Button | occupied box | `page.tsx:740-758` | same | `⏹ توقف` / `▶️ ادامه بازی` | inline `:744,753` | `onClick` `:743`→`handleStopGame`; `:752`→`setResumeGameTable` | `t.is_game_stopped` | two variants |
| non-boardgame box | div | card | `page.tsx:764-830` | same | `وضعیت میز:` / `میز فعال کافه`/`پذیرش کافه (غیر بردگیم)` | inline `:765-776` | — | `isNonBoardgame`, `normalCafeMode` | — |
| customer select | Select | non-bg box | `page.tsx:782-794` | same | `مشتری مهمان (بدون اتصال به باشگاه)` + options | inline `:786` | `onChange` `:785` → `handleAssignNonBoardgameCustomer` | `clubCustomers`, `savingNbgCustTableId` | disabled while saving `:784` |
| unpaid/empty line (non-bg) | div | non-bg box | `page.tsx:797-808` | same | `سفارشات باز کافه:` / `هنوز سفارشی...` | inline `:798-806` | — | `t.unpaid_orders_count` | — |
| btn "سفارشات کافه" (non-bg) | Button | non-bg box | `page.tsx:812-819` | same | `☕ سفارشات کافه ({n})` | inline `:815` | `onClick` `:814` | — | — |
| btn "انتقال میز" (non-bg) | Button | non-bg box | `page.tsx:820-827` | same | `🔄 انتقال میز` | inline `:823` | `onClick` `:822` | — | — |
| reserved notice | div | card | `page.tsx:833-837` | same | `این میز دارای رزرو فعال برای شیفت جاری می‌باشد.` | inline `:834` | — | `t.status==='Reserved'` | — |
| btn "شروع بازی" (available) | Button | card actions | `page.tsx:845-852` | same | `▶ شروع بازی` | inline `:847` | `onClick` `:846` → `setStartSessionTable(t)` | `!normalCafeMode` | — |
| btn "اشغال میز" | Button | card actions | `page.tsx:853-860` | same | `☕ اشغال میز` | inline `:856` | `onClick` `:855` → `handleOccupyNonBoardgame` | — | — |
| btn "تسویه و فاکتور" | Button | card actions | `page.tsx:864-869` | same | `🧾 تسویه و فاکتور` | inline `:866` | `onClick` `:865` → `setCheckoutSessionId` | `isOccupied` | — |
| btn "چاپ فاکتور" | Button | card actions | `page.tsx:870-877` | same | `🖨️ چاپ فاکتور` | inline `:873` | `onClick` `:872` → `handlePrintProvisionalInvoice` | `isOccupied` | — |
| btn "لغو" | Button | card actions | `page.tsx:878-885` | same | `❌ لغو` | inline `:881` | `onClick` `:880` → `handleCancelSession` | `isOccupied` | — |
| btn "شروع بازی" (non-bg) | Button | card actions | `page.tsx:891-899` | same | `▶ شروع بازی` | inline `:894` | `onClick` `:893` | `!normalCafeMode && isNonBoardgame` | — |
| btn "تسویه کافه" | Button | card actions | `page.tsx:900-910` | same | `🧾 تسویه کافه` | inline `:906` | `onClick` `:902-905` → set checkout | `isNonBoardgame` | — |
| btn "چاپ پیش‌فاکتور" (non-bg) | Button | card actions | `page.tsx:912-919` | same | `🖨️ چاپ پیش‌فاکتور` | inline `:915` | `onClick` `:914` | `isNonBoardgame` | — |
| btn "آزادسازی و لغو میز" | Button | card actions | `page.tsx:920-929` | same | `❌ آزادسازی و لغو میز` | inline `:924` | `onClick` `:923` | `canRemoveTableItems(role)` `:920` | role-gated |
| btn "تغییر وضعیت به خالی" | Button | card actions | `page.tsx:931-941` | same | `تغییر وضعیت به خالی و آماده` | inline `:937` | `onClick` `:933-936` → `api.tables.update` | else branch | — |

#### Dashboard inline modals

| ID / name | Type | Parent | Defined at | Rendered at | Visible text | Styling source | Event handler | State / props | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `StartSessionModal` | Dialog | page | `page.tsx:951-962` | `StartSessionModal.tsx` | (see component) | — | `onSuccess={loadData}` | `startSessionTable`, `preselectedGameForStart` | dynamic import `:20` |
| `ResumeGameModal` | Dialog | page | `page.tsx:965-972` | `ResumeGameModal.tsx` | (see component) | — | `onSuccess={loadData}` | `resumeGameTable` | dynamic `:21` |
| `TableCafeOrdersModal` | Dialog | page | `page.tsx:976-983` | `TableCafeOrdersModal.tsx` | (see component) | — | `onSuccess={loadData}` | `cafeOrdersModalTable` | dynamic `:24` |
| `TableGameServicesModal` | Dialog | page | `page.tsx:986-993` | `TableGameServicesModal.tsx` | (see component) | — | `onSuccess={loadData}` | `gameServicesModalTable` | dynamic `:25` |
| `QrScannerModal` | Dialog | page | `page.tsx:995-1000` | `QrScannerModal.tsx` | `اسکن QR کد بردگیم جهت شروع بازی روی میز` | — | `onScanSuccess={handleGameScanned}` | `quickQrOpen` | dynamic `:23` |
| `CheckoutModal` | Dialog | page | `page.tsx:1057-1073` | `CheckoutModal.tsx` | (see component) | — | `onSuccess` closes+reload | `checkoutSessionId`, `checkoutTable` | dynamic `:22` |
| table-picker modal | div overlay | page | `page.tsx:1003-1054` | same | `بازی «{name}» اسکن شد` | inline `:1004-1051` | close `:1017`/`:1046` | `tablePickerGame` | shown when >1 free table |
| table-picker option | Button ×N | picker | `page.tsx:1028-1039` | map `:1025` | `میز شماره {n}` / `ظرفیت: {n} نفر` | inline `:1031` | `onClick` `:1030` → `handleSelectTableForScannedGame` | free tables | — |
| picker close ✕ | Button | picker | `page.tsx:1016-1021` | same | `✕` | inline `:1018` | `onClick` `:1017` | — | — |
| picker cancel | Button | picker | `page.tsx:1044-1050` | same | `انصراف` | inline `:1047` | `onClick` `:1046` | — | — |
| printer-select modal | div overlay | page | `page.tsx:1077-1133` | same | `انتخاب چاپگر برای چاپ پیش‌فاکتور` | inline `:1078-1129` | close `:1086`/`:1125` | `preInvoicePrinterModal` | shown when >1 invoice printer |
| printer option | Button ×N | printer modal | `page.tsx:1097-1120` | map `:1097` | `{pr.name}` + connection type + `آماده چاپ` | inline `:1108-1117` | `onClick` `:1102` → `executeProvisionalPrint` | `printers`, `printing` | disabled while printing |
| printer cancel | Button | printer modal | `page.tsx:1123-1129` | same | `انصراف` | inline `:1126` | `onClick` `:1125` | — | — |
| transfer modal | div overlay | page | `page.tsx:1135-1243` | same | `🔄 انتقال نشست میز شماره {n}` | inline `:1136-1237` | close `:1144`/`:1226` | `transferSourceTable` | — |
| transfer info box | div | transfer modal | `page.tsx:1151-1171` | same | `بازی جاری:` / `تعداد بازیکنان:` / `سفارشات باز:` | inline `:1151-1170` | — | `transferSourceTable`, `normalCafeMode` | — |
| no-target warning | div | transfer modal | `page.tsx:1173-1176` | same | `⚠️ در حال حاضر هیچ میز خالی و آماده‌ای برای انتقال وجود ندارد.` | inline `:1174` | — | available count 0 | conditional |
| transfer form | `<form>` | transfer modal | `page.tsx:1178-1239` | same | `انتخاب میز مقصد آماده:` | inline `:1178-1238` | `onSubmit={handleConfirmTransfer}` `:1178`; handler `:134-162` | `transferTargetId`,`transferNotes`,`transferNotifyKitchen`,`submittingTransfer` | — |
| target select | Select | transfer form | `page.tsx:1183-1197` | same | options `میز شماره {n} (ظرفیت {n} نفر)` | inline `:1187` | `onChange` `:1185` | `transferTargetId` | required |
| notify-kitchen checkbox | Checkbox | transfer form | `page.tsx:1200-1208` | same | `اطلاع‌رسانی به آشپزخانه (...)` | inline `:1200-1207` | `onChange` `:1204` | `transferNotifyKitchen` | — |
| notes input | TextInput | transfer form | `page.tsx:1214-1220` | same | placeholder `مثلاً: جابجایی به میز بزرگتر...` | inline `:1219` | `onChange` `:1218` | `transferNotes` | label `:1211-1213` |
| transfer cancel | Button | transfer form | `page.tsx:1224-1230` | same | `انصراف` | inline `:1227` | `onClick` `:1226` | — | — |
| transfer submit | Button | transfer form | `page.tsx:1231-1237` | same | `تایید و انتقال میز` / `در حال انتقال...` | inline `:1234` | submit | `submittingTransfer` | disabled while submitting |

---

## 4. Global styling & theming

- **Design tokens (source of truth):** `src/app/globals.css:8-76` — CSS custom
  properties for light (`:root`) and dark (`.dark`): surfaces, ink, borders,
  brand, elevation, radius. Change global colors here first.
- **Tailwind theme extension:** `tailwind.config.js:10-63` — `cafe` palette
  `:13-25`, `brand` colors `:26-32`, shadows `:34-39`, z-index `:43-49`,
  fonts `:50-53`, keyframes `:54-62`. `darkMode: 'class'` `:3`.
- **Dark-mode overrides:** `src/app/globals.css:145-419` rewrite Tailwind
  utility classes (`bg-white`, `bg-slate-*`, `text-*`, status colors, form
  controls, `header`, `aside`) under `.dark`. Components ship light classes and
  still work in dark mode because of this.
- **Focus ring / a11y:** `globals.css:107-111` (`:focus-visible` ring),
  reduced-motion `:463-473`.
- **Animations:** `pulse-subtle` `:421-424,459-461`;
  `reservation-warning-pulse` `:427-457` (dashboard alert cards).
- **Print styles:** `globals.css:475-883` — thermal receipts, invoice tables,
  QR label sheets, modal isolation (critical for `/invoices`, POS receipts).
- **Theme bootstrap (no flash):** inline script `layout.tsx:37-51` reads
  `localStorage.theme` before paint; toggle logic `ThemeToggle.tsx:22-32`.
- **Body typography / RTL:** `globals.css:88-98`; font wiring
  `layout.tsx:13-22,53`.

To restyle globally: edit tokens in `globals.css:8-76`, then Tailwind palette in
`tailwind.config.js:12-53`. Per-component looks are inline Tailwind class
strings in each JSX element (cite the element's own line).

---

## 5. Strings & localization

- **No i18n framework.** No `next-intl`/`react-intl`/`useTranslation` anywhere
  (grep returned nothing). All UI text is **hardcoded Persian string literals**
  in JSX.
- **App metadata / title:** `src/app/layout.tsx:24-27`; dynamic document title
  `Header.tsx:33,42,69`.
- **Role labels:** `src/lib/auth.ts:108` (`getRoleLabel`).
- **Table status labels:** `src/lib/utils.ts:202` (`tableStatusLabels`),
  resolver `utils.ts:190` (`getTableStatusConfig`).
- **Nav labels** live in data arrays: Sidebar `Sidebar.tsx:26-37,46-55,57-64`;
  MobileBottomNav `:22-30,32-38`; inventory tabs `inventory/layout.tsx:57-66`.
- **Numeric formatting:** `toPersianDigits` `utils.ts:23`, `formatPrice`
  (same module) convert digits/currency for display.
- To change a string: edit the literal at the cited JSX line. To add a language,
  you must introduce an i18n layer (none exists today) — see §9.

---

## 6. Event handler index

| Handler | Element(s) | File:line |
|---|---|---|
| `toggleShift` | Header shift button | `Header.tsx:81-98` (wired `:127`) |
| `handleLogout` | Header logout | `Header.tsx:100-103` (wired `:170`) |
| `toggleTheme` | ThemeToggle button | `ThemeToggle.tsx:22-32` (wired `:43`) |
| `showToast` | global | `Toast.tsx:13-17` |
| `handleActivate` | AppGuard license form | `AppGuard.tsx:62-84` (wired `:196`) |
| `handleFileUpload` | AppGuard file input | `AppGuard.tsx:86-95` (wired `:206`) |
| `copyInstallationId` | AppGuard install-id btn | `AppGuard.tsx:97-105` (wired `:156`) |
| `handleLogin` | Login submit | `login/page.tsx:29-48` (wired `:52`) |
| `handleSubmit` | Login form | `login/page.tsx:50-53` (wired `:72`) |
| `executeProvisionalPrint` | dashboard print flows | `page.tsx:54-70` |
| `handlePrintProvisionalInvoice` | print buttons | `page.tsx:72-95` |
| `handleOccupyNonBoardgame` | "اشغال میز" | `page.tsx:97-105` |
| `openTransferModal` | "انتقال"/"انتقال میز" | `page.tsx:122-132` |
| `handleConfirmTransfer` | transfer form submit | `page.tsx:134-162` |
| `handleResumeGame` | resume flows | `page.tsx:165-177` |
| `handleAssignNonBoardgameCustomer` | customer select | `page.tsx:180-192` |
| `handleStopGame` | "توقف" | `page.tsx:194-205` |
| `handleCancelSession` | "لغو"/"آزادسازی" | `page.tsx:207-232` |
| `handleGameScanned` | QR scan success | `page.tsx:234-246` |
| `handleSelectTableForScannedGame` | table-picker option | `page.tsx:248-253` |
| `loadData` | polling / onSuccess | `page.tsx:269-289` |

---

## 7. Assets

- **Font:** `src/fonts/Vazirmatn-Variable.ttf` (loaded `layout.tsx:13-22`),
  license `src/fonts/Vazirmatn-OFL.txt`.
- **No static image assets** (no `public/` directory, no `.svg/.png/.ico`
  files outside node_modules).
- **Icons are emoji literals** inline in JSX (e.g. `🎲` `Header.tsx:110`,
  `📊` `Sidebar.tsx:27`, `🧾` `page.tsx:868`). To change an icon, edit the emoji
  at its cited line.
- **Dynamic images:** QR codes rendered as `<img src={qr_svg}>` from API data —
  `boardgames/page.tsx:668`, `boardgames/qr-catalog/page.tsx:173`.
- **Favicon:** none referenced in `layout.tsx` (no `icon`/`favicon` metadata).

---

## 8. "How to change X" quick guide

- **Rename a button:** find its row above → edit the literal text at the
  "Defined at" line (e.g. "تسویه و فاکتور" at `page.tsx:868`).
- **Add a sidebar nav item:** add an object to the relevant array
  (`Sidebar.tsx:26-37` main, `:46-55` inventory, `:57-64` admin); the `.map`
  at `:77`, `:108`, `:136` renders it automatically. `href` must match a route.
- **Add a mobile bottom tab:** add to `MobileBottomNav.tsx:22-30`; rendered by
  map `:45-62`.
- **Add a dashboard quick action:** add a `<Link>` in the welcome card
  `page.tsx:344-363` (copy the pattern at `:345-350`).
- **Restyle inputs globally:** edit `.dark input/select/textarea` block
  `globals.css:237-254`; light-mode input styling is inline per element or via
  `:focus-visible` `:107-111`.
- **Change brand color:** `globals.css:30-35` (light) and `:66-71` (dark), plus
  Tailwind `brand` in `tailwind.config.js:26-32`.
- **Change cafe name shown in header:** it comes from
  `settings.cafe_name`/`localStorage.cafe_name` (`Header.tsx:30-34,64-66`);
  change via the Settings screen, not code.
- **Add a modal to the dashboard:** create the component, add a `next/dynamic`
  import near `page.tsx:20-25`, add state + a conditional render near the other
  modals `page.tsx:950-1073`.
- **Change table status colors/labels:** `src/lib/utils.ts:190-202`.

---

## 9. Known gaps / risks

- **Scope not yet enumerated (pending confirmation):** 24 remaining route
  screens (see §2) and 6 imported dashboard dialogs
  (`StartSessionModal`, `ResumeGameModal`, `CheckoutModal`, `QrScannerModal`,
  `TableCafeOrdersModal`, `TableGameServicesModal`) plus other shared dialogs
  (`TablePlayersModal`, `ChangeGameModal`, `SettingsModals`,
  `InvoicePrintModals`, `ShamsiDateFilter`, `ShamsiDateTimePicker`,
  `KitchenReceiptHistorySection`, `LicenseSettingsSection`,
  `NormalCafeModeSettingsSection`, `PrintTemplateSettingsSection`).
- **Generated/dynamic elements:** all `.map(...)`-driven lists (nav items,
  KPI cards, table cards, group tabs, printer options, select options) are
  data-driven; counts vary at runtime. Cited lines point at the template, not
  each instance.
- **Duplicated UI patterns (not dead code):** table cards, start/checkout
  buttons, and modal shells repeat per status branch in `page.tsx`
  (`:842-941`). Same strings appear in multiple files — search before editing.
- **Very large files** (harder to navigate): `invoices/page.tsx` (3,828),
  `CheckoutModal.tsx` (2,065), `tables/page.tsx` (1,615),
  `employees/page.tsx` (1,571), `settings/page.tsx` (1,535).
- **No i18n:** adding another language requires architectural work; every
  string is inline.
- **No image/icon system:** emoji icons are not themeable via CSS color and
  render differently per OS — a design risk, not a bug.
- **Dark mode relies on CSS overrides** (`globals.css:145-419`); new Tailwind
  color classes not covered there may look wrong in dark mode.
- **⚠ UNVERIFIED:** exact runtime behavior of role-gated branches
  (`isSalon`, `isAdmin`, `normalCafeMode`) depends on backend-provided user
  role and settings; verified only by code reading.
