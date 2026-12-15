# 🎲 Boardgame Café Management System
### سامانه جامع مدیریت کافه بردگیم

[![Backend Smoke](https://github.com/OWNER/boardgame-cafe/actions/workflows/backend-smoke.yml/badge.svg)](.github/workflows/backend-smoke.yml)
![Python](https://img.shields.io/badge/python-3.11-blue)
![Node](https://img.shields.io/badge/node-%3E%3D20-green)
![Next.js](https://img.shields.io/badge/Next.js-14.2.35-black)
![FastAPI](https://img.shields.io/badge/FastAPI-pinned-009688)
![License](https://img.shields.io/badge/license-Ed25519%20signed-orange)

> **EN** — A complete, mobile-first, Persian (RTL) café-management ERP for boardgame cafés: table & session control, per-person time-based billing, café POS, inventory, CRM, reservations, reporting, licensing, and a lightweight offline-first deployment story.
>
> **FA** — یک سامانه یکپارچه و موبایل‌محور (فارسی / RTL) برای مدیریت کامل کافه بردگیم: کنترل میز و سشن، صورت‌حساب بر اساس زمان اختصاصی هر نفر، صندوق کافه، انبار، باشگاه مشتریان، رزرو، گزارش‌ها، لایسنس و استقرار آفلاین.

---

## 📖 Table of Contents | فهرست مطالب

1. [Overview | معرفی](#1-overview--معرفی)
2. [Features | امکانات](#2-features--امکانات)
3. [Architecture | معماری](#3-architecture--معماری)
4. [Repository Structure | ساختار مخزن](#4-repository-structure--ساختار-مخزن)
5. [Quick Start | شروع سریع](#5-quick-start--شروع-سریع)
6. [Default Credentials | حساب‌های پیش‌فرض](#6-default-credentials--حساب‌های-پیش‌فرض)
7. [Pricing & Billing Model | مدل قیمت‌گذاری](#7-pricing--billing-model--مدل-قیمت‌گذاری)
8. [API Overview | نمای کلی API](#8-api-overview--نمای-کلی-api)
9. [Development & Tests | توسعه و آزمون](#9-development--tests--توسعه-و-آزمون)
10. [Deployment | استقرار](#10-deployment--استقرار)
11. [Risks & Limitations | ریسک‌ها و محدودیت‌ها](#11-risks--limitations--ریسک‌ها-و-محدودیت‌ها)
12. [Latest Commit & Changelog | آخرین کامیت و تغییرات](#12-latest-commit--changelog--آخرین-کامیت-و-تغییرات)
13. [Additional Documentation | مستندات بیشتر](#13-additional-documentation--مستندات-بیشتر)

---

## 1. Overview | معرفی

**EN**
This is a single-tenant, self-hosted ERP for a boardgame café. It is built as a FastAPI backend + Next.js (App Router) frontend, stores data in PostgreSQL (SQLite fallback for local/dev), and is designed to run on a single café PC or a small server, optionally exposed securely via a Cloudflare quick tunnel. The UI is Persian-first and RTL, uses the Jalali calendar, and supports Toman/Rial display switching.

**FA**
این یک ERP تک‌مستأجره و خودمیزبان برای کافه بردگیم است. بک‌اند با FastAPI و فرانت‌اند با Next.js (App Router) ساخته شده، داده‌ها در PostgreSQL ذخیره می‌شود (با فالبک SQLite برای توسعه) و برای اجرا روی یک سیستم کافه یا سرور کوچک طراحی شده است؛ به‌صورت اختیاری می‌توان آن را با Cloudflare Tunnel به‌صورت امن در اینترنت منتشر کرد. رابط کاربری فارسی و RTL است، از تقویم جلالی استفاده می‌کند و نمایش تومان/ریال را پشتیبانی می‌کند.

---

## 2. Features | امکانات

### 2.1 Boardgame Sessions & Tables | سشن بازی و میزها
**EN**
- Visual table grid with live per-player timers, game segments, unpaid orders, and reservation alerts.
- Game sessions with **segments**: change or add a boardgame mid-session without resetting player time.
- **Participants** with staggered arrivals, early checkout per player, editable join/leave times, and end-table settlement.
- Reservation calendar with overlap protection.
- Table groups / tabs, table transfer, and a read-only `GET /tables/visual` plus lightweight `GET /tables/summary` for polling.
- Real/non-real table tagging: non-real entries (personnel, events, bookkeeping) stay usable operationally but are excluded from dashboard table KPIs, table reports, and the table-report Excel export.
- Admin maintenance endpoint (`POST /tables/maintenance/cleanup`) for stale-state cleanup and dashboard reconciliation.

**FA**
- شبکه بصری میزها با تایمر زنده هر بازیکن، بخش‌های بازی، سفارش‌های پرداخت‌نشده و هشدار رزرو.
- سشن بازی با **بخش‌ها (Segments)**: تغییر یا افزودن بازی در میانه سشن بدون ریست شدن زمان بازیکنان.
- **بازیکنان** با ورود پله‌ای، تسویه زودهنگام هر نفر، ویرایش زمان ورود/خروج و پایان کامل میز.
- تقویم رزرو با جلوگیری از تداخل.
- گروه میز / تب، انتقال میز، و اندپوینت فقط‌خواندنی `GET /tables/visual` به‌همراه `GET /tables/summary` سبک برای پولینگ.
- برچسب «واقعی / غیرواقعی» برای میزها: میزهای غیرواقعی (پرسنل، رویدادها، ثبت داخلی) در عملیات قابل استفاده می‌مانند اما در آمار میزهای داشبورد، گزارش میزها و خروجی اکسل شمرده نمی‌شوند.
- اندپوینت نگهداری مدیر (`POST /tables/maintenance/cleanup`) برای پاک‌سازی وضعیت‌های کهنه و همگام‌سازی داشبورد.

### 2.2 Billing & Invoices | صورت‌حساب و فاکتور
**EN**
- Per-person, time-based pricing with 30-minute ceiling rounding, grace period, max billable hours, and member/non-member rates.
- Historical rate preservation: the applied hourly rate is snapshotted on each invoice line.
- Settlement discounts targeted at `boardgame` / `cafe` / `invoice`, fixed or percent.
- Invoice search & multi-filter, detail view, historical edit, void (with loyalty rollback), cancel, soft delete, restore, print/PDF, and POS dispatch.
- Partial settlement and grouped orders; multiple payment methods with allocation.

**FA**
- قیمت‌گذاری بر اساس زمان اختصاصی هر نفر با گرد کردن سقفی ۳۰ دقیقه، بازه تنفس، سقف ساعات مشمول و نرخ عضو/غیرعضو.
- حفظ نرخ تاریخی: نرخ ساعتی اعمال‌شده در هر ردیف فاکتور ذخیره می‌شود.
- تخفیف تسویه با هدف `boardgame`/`cafe`/`invoice` و نوع ثابت یا درصدی.
- جستجو و فیلتر چندگانه فاکتور، مشاهده جزئیات، ویرایش تاریخی، ابطال (با بازگرداندن امتیاز)، لغو، حذف نرم، بازیابی، چاپ/PDF و ارسال به POS.
- تسویه جزئی و سفارش‌های گروهی؛ چند روش پرداخت با تخصیص مبلغ.

### 2.3 Café POS, Orders & Kitchen | صندوق کافه، سفارش و آشپزخانه
**EN**
- Café product catalog, orders (add/edit/remove items, pay), grouped orders.
- Kitchen tickets: diff, dispatch, resend/retry, HTML ticket rendering.
- Kitchen printers: network/USB discovery, test print, per-product printer routing, print-template settings.
- A standalone lightweight HTML POS (`/pos`) for basic terminals.

**FA**
- کاتالوگ محصولات کافه، سفارش‌ها (افزودن/ویرایش/حذف آیتم، پرداخت) و سفارش‌های گروهی.
- تیکت آشپزخانه: diff، ارسال، ارسال مجدد/تلاش مجدد و رندر HTML تیکت.
- چاپگرهای آشپزخانه: کشف شبکه/USB، چاپ آزمایشی، مسیردهی چاپگر به‌ازای محصول و تنظیمات قالب چاپ.
- یک POS سبک و مستقل به‌صورت HTML (`/pos`) برای ترمینال‌های ساده.

### 2.4 Inventory & Recipes | انبار و دستور پخت
**EN**
- Inventory items, stock receipts, adjustments, transactions, batches & batch allocations, discrepancies.
- Recipes and ingredient consumption tied to invoice processing.
- Shopping list with auto-generation, movement reports, and CSV export.

**FA**
- اقلام انبار، رسید خرید، تعدیل، تراکنش‌ها، بچ‌ها و تخصیص بچ، مغایرت‌ها.
- دستور پخت و مصرف مواد اولیه متصل به پردازش فاکتور.
- لیست خرید با تولید خودکار، گزارش گردش و خروجی CSV.

### 2.5 CRM, Reservations & Staff | باشگاه مشتریان، رزرو و پرسنل
**EN**
- Customers, membership levels, subscriptions, loyalty points (integer split among members only), visit history, Excel export.
- Employees with clock-in/out shifts, attendance summary, recycle bin (restore/permanent delete), Excel export.
- Staff accounts with balance, transactions, per-period reports, and manual adjustments.

**FA**
- مشتریان، سطوح عضویت، اشتراک، امتیاز وفاداری (تقسیم صحیح فقط میان اعضا)، تاریخچه حضور و خروجی اکسل.
- پرسنل با شیفت ورود/خروج، خلاصه حضور، سطل بازیافت (بازیابی/حذف دائمی) و خروجی اکسل.
- حساب پرسنل با موجودی، تراکنش‌ها، گزارش دوره‌ای و تعدیل دستی.

### 2.6 Catalog, Shelves & Boardgames | کاتالوگ، قفسه و بازی‌ها
**EN**
- Boardgame catalog with ownership, personnel proficiency links, QR codes and a public QR catalog page.
- Shelves and shelf positions for physical location tracking.
- Game services / events attachable to a table session.

**FA**
- کاتالوگ بردگیم با مالکیت، اتصال مهارت پرسنل، QR و صفحه کاتالوگ QR عمومی.
- قفسه‌ها و موقعیت‌های قفسه برای ردیابی مکان فیزیکی.
- خدمات/رویدادهای بازی قابل افزودن به سشن میز.

### 2.7 Reports & Audit | گزارش‌ها و ممیزی
**EN**
- Dashboard (aggregate-based, cached, side-effect free), customer/boardgame/table/financial/cafe-item reports, Excel exports.
- Audit log with list, export, and clear.

**FA**
- داشبورد (مبتنی بر aggregate، کش‌شده و بدون عوارض جانبی)، گزارش مشتری/بازی/میز/مالی/محصولات کافه و خروجی اکسل.
- لاگ ممیزی با فهرست، خروجی و پاک‌سازی.

### 2.8 Platform: Auth, License, Modes, Sync, Backup | زیرساخت
**EN**
- JWT auth with roles `admin`, `manager`, `staff`, `salon` (restricted).
- **Ed25519-signed license** with activation, status, audit log, and clock-tamper detection.
- **Normal Café Mode**: one toggle that server-side blocks all boardgame endpoints while keeping café features.
- **Two-way Google Sheets sync** (Apps Script Web App or Service Account) with a durable retry queue and exponential backoff.
- **JSON backup & restore**: export, download, validate, import, upload.
- Persian RTL UI, Jalali calendar, Toman/Rial display toggle, dark/light theme.

**FA**
- احراز هویت JWT با نقش‌های `admin`، `manager`، `staff` و `salon` (محدود).
- **لایسنس امضاشده با Ed25519** با فعال‌سازی، وضعیت، لاگ ممیزی و تشخیص دستکاری ساعت.
- **حالت کافه نرمال**: یک کلید که همه اندپوینت‌های بردگیم را در سمت سرور مسدود می‌کند و امکانات کافه را حفظ می‌کند.
- **همگام‌سازی دوطرفه Google Sheets** (Apps Script یا Service Account) با صف تلاش مجدد پایدار و backoff نمایی.
- **پشتیبان‌گیری و بازیابی JSON**: خروجی، دانلود، اعتبارسنجی، ورود، آپلود.
- رابط فارسی RTL، تقویم جلالی، تغییر نمایش تومان/ریال و تم روشن/تیره.

---

## 3. Architecture | معماری

### 3.1 Technology Stack | پشته فناوری

| Layer | Technology |
| :--- | :--- |
| Frontend | Next.js 14.2.35 (App Router), React 18.3.1, TypeScript 5.9.3, Tailwind CSS 3.4.19 |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, Uvicorn (Python 3.11 target) |
| Database | PostgreSQL 15 (SQLite fallback for local/dev) |
| Auth | JWT (python-jose), passlib/bcrypt |
| Licensing | Ed25519 (cryptography) |
| Extras | qrcode, Pillow, openpyxl, httpx |
| Packaging | Docker Compose, Cloudflare Tunnel, PyInstaller (Windows), Render |

### 3.2 Component Overview | نمای اجزا

```mermaid
flowchart LR
    subgraph Clients
        Browser["Desktop / Tablet browser"]
        Mobile["Mobile (LAN / tunnel)"]
        POS["Lightweight HTML POS"]
    end

    subgraph Frontend["Next.js Frontend :3000"]
        Pages["App Router pages"]
        Provider["Settings / CafeMode / Currency provider"]
        ApiClient["lib/api.ts (cache + proxy)"]
    end

    subgraph Backend["FastAPI Backend :8000"]
        MW["SecurityMiddleware (license + normal-cafe)"]
        Routers["/api/v1 routers"]
        Services["billing / dashboard / inventory / sheets services"]
    end

    DB[("PostgreSQL")]
    Sheets["Google Sheets"]
    Printers["Kitchen printers"]

    Browser --> Pages
    Mobile --> Pages
    POS --> Routers
    Pages --> Provider --> ApiClient --> MW --> Routers --> Services --> DB
    Services -. two-way sync .-> Sheets
    Services -. dispatch .-> Printers
```

**Key design patterns | الگوهای کلیدی**
- **EN** — Read-only polling endpoints, in-process short TTL caches (license, settings, dashboard), gzip, and visibility-aware polling. Money is stored in Toman; the UI converts to Rial for display only.
- **FA** — اندپوینت‌های پولینگ فقط‌خواندنی، کش کوتاه‌مدت درون‌فرآیندی (لایسنس، تنظیمات، داشبورد)، gzip و پولینگ وابسته به نمایش تب. مبالغ در دیتابیس به تومان ذخیره و فقط در UI به ریال تبدیل می‌شوند.

---

## 4. Repository Structure | ساختار مخزن

```text
boardgame-cafe/
├── backend/
│   ├── app/
│   │   ├── api/v1/        # 27 routers (auth, tables, sessions, invoices, inventory, …)
│   │   ├── core/          # config, database, security, jalali, currency, qr
│   │   ├── models/        # SQLAlchemy models
│   │   ├── schemas/       # Pydantic v2 schemas
│   │   └── services/      # billing, dashboard, inventory, license, sheets, …
│   ├── alembic/           # migrations (single head: 019)
│   ├── scripts/           # ensure_migrations.py
│   ├── tests/             # 17 test modules
│   ├── requirements.in    # direct deps (source of truth)
│   ├── requirements.txt   # pinned, hash-locked (uv)
│   ├── init_db.py         # explicit bootstrap + seed
│   └── entrypoint.sh      # migrations → init_db → uvicorn
├── frontend/
│   ├── src/app/           # App Router pages (tables, invoices, inventory, pos, …)
│   ├── src/components/    # modals, header/sidebar, providers
│   ├── src/lib/           # api.ts, auth, cafeMode, currency, jalali, polling
│   ├── .nvmrc             # Node 20
│   └── package.json       # pinned versions + lockfile
├── docs/                  # license, update, backup, financial, performance docs
├── packaging/windows/     # PyInstaller + Inno Setup installer
├── tools/license_generator.py
├── docker-compose.yml     # db + backend + frontend + cloudflare tunnel
├── start.sh / local.sh    # orchestration scripts
└── render.yaml            # Render deployment
```

---

## 5. Quick Start | شروع سریع

### 5.1 Docker Compose (recommended) | داکر کامپوز (پیشنهادی)

**EN** — Starts PostgreSQL, backend, frontend, and an optional Cloudflare tunnel.
**FA** — PostgreSQL، بک‌اند، فرانت‌اند و تونل اختیاری Cloudflare را راه‌اندازی می‌کند.

```bash
./start.sh                 # build + up (detached)
./start.sh --tunnel        # also print the public trycloudflare URL
./start.sh --logs          # follow logs
./start.sh --stop          # stop services

# or directly:
docker compose up --build -d
docker compose logs -f tunnel
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- The backend entrypoint runs `ensure_migrations.py` → `init_db.py` → `uvicorn` automatically.

### 5.2 Local (no Docker) | اجرای محلی (بدون داکر)

**EN** — One command bootstraps a venv, installs deps (skipped when unchanged), prepares the DB, and runs both servers.
**FA** — یک دستور، محیط مجازی می‌سازد، وابستگی‌ها را نصب می‌کند (در صورت عدم تغییر رد می‌شود)، دیتابیس را آماده و هر دو سرور را اجرا می‌کند.

```bash
./run-local.sh          # or: ./start.sh --local
```

**Prerequisites | پیش‌نیازها:** Python 3.11+, Node.js ≥ 20 (see `frontend/.nvmrc`), PostgreSQL 14+ (or `ALLOW_SQLITE_FALLBACK=true`).

### 5.3 Manual | دستی

```bash
# Backend
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env          # then edit values
python scripts/ensure_migrations.py
python init_db.py                # creates schema + seeds admin
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Frontend (new terminal)
cd frontend
npm ci
npm run dev
```

> **EN** — `uvicorn` no longer auto-creates tables at import. Run `init_db.py` (or the entrypoint) first.
> **FA** — دیگر `uvicorn` جداول را در زمان import نمی‌سازد؛ ابتدا `init_db.py` (یا entrypoint) را اجرا کنید.

---

## 6. Default Credentials | حساب‌های پیش‌فرض

> **EN** — `init_db.py` seeds **only** the admin account. Create manager/staff/salon users from the Staff/Users pages after first login. Change the password and `SECRET_KEY` before production.
> **FA** — `init_db.py` **فقط** حساب مدیر را می‌سازد. سایر نقش‌ها را پس از ورود از صفحه پرسنل/کاربران ایجاد کنید. پیش از محیط عملیاتی، رمز و `SECRET_KEY` را تغییر دهید.

| Role | Username | Password | Access |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin` | `admin123` | Full access: settings, pricing, invoices, license, audit, backup |
| Manager | *(create manually)* | — | Tables, sessions, orders, invoices, reports |
| Staff | *(create manually)* | — | Day-to-day table/session/order operations |
| Salon | *(create manually)* | — | Restricted salon role (boardgame endpoints excluded) |

---

## 7. Pricing & Billing Model | مدل قیمت‌گذاری

**Core rule | قاعده اصلی**

$$\text{player cost} = \text{billable minutes} \times \frac{\text{hourly rate per person}}{60}$$

$$\text{billable\_minutes} = \lceil \frac{\text{actual\_minutes}}{\text{interval\_minutes}} \rceil \times \text{interval\_minutes}$$

- **EN** — Default rate is `80,000` Toman/person/hour (`DEFAULT_HOURLY_RATE_PER_PERSON`), default rounding interval `30` minutes (`billing_interval_minutes`). Billing is per person and independent of game, table, or group size. Game changes do **not** reset time and do **not** double-charge; rounding is applied once to total presence, not per segment.
- **FA** — نرخ پیش‌فرض `۸۰,۰۰۰` تومان به‌ازای هر نفر در ساعت و بازه گرد کردن پیش‌فرض `۳۰` دقیقه است. محاسبه به‌ازای هر نفر و مستقل از بازی، میز یا تعداد افراد است. تغییر بازی زمان را ریست نمی‌کند و هزینه را دوباره حساب نمی‌کند؛ گرد کردن یک‌بار روی کل حضور اعمال می‌شود، نه به‌ازای هر بخش.

| Actual | Billable (30m) | Cost @ 80k |
| ---: | ---: | ---: |
| 30 min | 30 | 40,000 |
| 45 min | 60 | 80,000 |
| 61 min | 90 | 120,000 |
| 91 min | 120 | 160,000 |

Settings live under `/settings` (`game_service_hourly_price_per_person`, `billing_interval_minutes`, grace period, max billable hours, member rates, etc.).

---

## 8. API Overview | نمای کلی API

Base path: `/api/v1` (Swagger at `/docs`). A lightweight HTML POS is served at `/pos`.

| Group | Prefix | Highlights |
| :--- | :--- | :--- |
| Auth | `/auth` | login, me |
| License | `/license` | status, activate, audit |
| Tables | `/tables` | visual, summary, maintenance/cleanup, actions |
| Sessions | `/sessions` | start, change-game, add-game, segments, checkout |
| Invoices | `/invoices` | list/filter, manual, void, cancel, restore, print/pdf |
| Orders | `/orders` | create, items, pay |
| Customers | `/customers` | CRM, membership, points, visits, excel |
| Inventory | `/inventory` | items, receipts, recipes, batches, reports |
| Reservations | `/reservations` | CRUD with overlap protection |
| Employees | `/employees` | shifts, attendance, recycle bin |
| Staff Accounts | `/staff-accounts` | balances, transactions, reports |
| Boardgames | `/boardgames` | CRUD, QR, Google Sheets sync |
| Shelves | `/shelves` | shelves & positions |
| Game Services | `/game-services` | catalog + per-table services |
| Kitchen | `/kitchen-tickets`, `/printers` | dispatch, retry, printers |
| Reports | `/reports` | dashboard, financial, exports |
| Settings | `/settings` | pricing, currency, cafe mode, templates |
| Backup | `/backup` | export/import/validate/upload |
| Audit | `/audit` | list, export, clear |

---

## 9. Development & Tests | توسعه و آزمون

```bash
# Backend tests (17 modules)
cd backend
python -m pytest tests -q

# Import smoke (also run in CI)
python -W default -c "import app.main"

# Frontend
cd frontend
npm run lint
npm run build
```

- **EN** — CI (`.github/workflows/backend-smoke.yml`) installs the pinned lockfile, runs `pip check`, verifies the lock matches `requirements.in`, and fails if import emits Pydantic v1 / SQLAlchemy 1.x deprecation warnings. Regenerate the lock after editing `requirements.in`:
  `uv pip compile requirements.in --universal --python-version 3.11 --generate-hashes -o requirements.txt`
- **FA** — CI قفل پین‌شده را نصب، `pip check` را اجرا، تطابق قفل با `requirements.in` را بررسی و در صورت هشدار منسوخ‌شدگی Pydantic/SQLAlchemy شکست می‌خورد. پس از تغییر `requirements.in` قفل را بازتولید کنید.

> **EN** — Some backend tests still carry pre-existing model drift (documented in the performance audit) and are not all green; the CI gate is the import smoke test, not the full suite.
> **FA** — برخی تست‌های بک‌اند هنوز drift مدلِ از قبل موجود دارند و همه سبز نیستند؛ گیت CI تست import است، نه کل مجموعه.

---

## 10. Deployment | استقرار

- **Docker Compose** — `db` (Postgres 15) + `backend` + `frontend` + `tunnel` (Cloudflare).
- **Cloudflare Quick Tunnel** — `./start.sh --tunnel` exposes a temporary `https://*.trycloudflare.com` URL without port forwarding.
- **Render** — `render.yaml` starts with `python scripts/ensure_migrations.py`.
- **Windows** — `packaging/windows/build.ps1` builds a PyInstaller `--onedir` bundle + Inno Setup installer.
- **Updates** — `update.sh` / `update.ps1` back up (`pg_dump` + config) and roll back on failure. See `docs/UPDATE_GUIDE.md`.

---

## 11. Risks & Limitations | ریسک‌ها و محدودیت‌ها

> **EN** — These are real, code-level risks to review before production. **FA** — این‌ها ریسک‌های واقعی در سطح کد هستند که پیش از محیط عملیاتی باید بررسی شوند.

| # | Risk | ریسک | Mitigation / Note |
| :-- | :--- | :--- | :--- |
| 1 | **Offline licensing is not tamper-proof.** A root user can patch code/DB. | لایسنس آفلاین ضد‌دستکاری مطلق نیست؛ کاربر root می‌تواند کد/دیتابیس را تغییر دهد. | Ed25519 signature + clock/watermark checks are best-effort; documented in `docs/LICENSE_SETUP.md`. |
| 2 | **Default secrets in repo.** `SECRET_KEY` default and the public key appear in `config.py`/`docker-compose.yml`; default `admin/admin123`. | مقادیر پیش‌فرض `SECRET_KEY`، کلید عمومی و `admin/admin123` در مخزن هستند. | Rotate `SECRET_KEY`, change admin password, and set real license keys per deployment. |
| 3 | **Permissive CORS.** `allow_origin_regex=".*"` with `allow_credentials=True`. | CORS باز با `allow_credentials=True`. | Restrict to known origins in production. |
| 4 | **Licence caching must not weaken enforcement.** Cached evaluation could mask expiry if misconfigured. | کش لایسنس نباید اجرای آن را تضعیف کند. | Cache only successful evaluations, short TTL, keep clock guard on every request. |
| 5 | **Self-healing moved to maintenance.** Stale pointers are reported but only persisted via admin cleanup. | خودترمیمی به اندپوینت نگهداری منتقل شده؛ تا اجرای آن، فقط گزارش می‌شود. | Schedule `POST /tables/maintenance/cleanup` or run after incidents. |
| 6 | **Polling cost scales with clients.** Every tablet polls; N+1 was fixed but frequency still costs. | هزینه پولینگ با تعداد کلاینت‌ها رشد می‌کند. | Visibility-aware polling + caches help; consider SSE later. |
| 7 | **Money stored as `Float` in sales/invoice models.** Rounding drift possible. | مبالغ در مدل‌های فروش/فاکتور از نوع `Float` هستند و ممکن است خطای گرد کردن رخ دهد. | Inventory uses `Numeric`; consider migrating financial fields to `Numeric`. |
| 8 | **Test suite drift.** Several backend tests fail pre-existing (model drift / missing license). | مجموعه تست‌ها drift دارند و برخی تست‌ها از قبل شکست می‌خورند. | CI gate is import smoke only; add query-count/latency regression tests (still TODO). |
| 9 | **SQLite fallback disabled by default.** Misconfigured Postgres surfaces as error (by design). | فالبک SQLite به‌صورت پیش‌فرض غیرفعال است. | Set `ALLOW_SQLITE_FALLBACK=true` only for local/dev. |
| 10 | **External Google Sheets dependency.** Rate limits / outages. | وابستگی به Google Sheets و محدودیت نرخ. | Durable queue with exponential backoff keeps core ops unaffected. |
| 11 | **Frontend on Next 14 / React 18** (not latest). | فرانت‌اند روی Next 14 / React 18 است. | Pinned deliberately for stability; upgrade is a separate effort. |
| 12 | **Backup restore is destructive by nature.** | بازیابی پشتیبان ذاتاً مخرب است. | Always export before import; `docs/BACKUP_PROCESS_AUDIT.md` covers coverage. |

---

## 12. Latest Commit & Changelog | آخرین کامیت و تغییرات

### `14a564ca` — *P2-2 Done* (2026-12-13)

**EN**
- **Backend lockfile:** `requirements.in` is the source of truth; `requirements.txt` is a fully pinned, hash-checked universal lock (uv, Python 3.11).
- **Duplicate driver removed:** only `psycopg2-binary` remains (matches `postgresql+psycopg2` URLs).
- **Pydantic v2 migration:** all schemas moved to `ConfigDict`, `field_validator`/`model_validator`, `min_length`, `sqlalchemy.orm` — no v1 deprecation warnings on import.
- **Frontend pinned:** exact versions (`next 14.2.35`, `react 18.3.1`, …), `engines.node >= 20`, `.nvmrc` = 20.
- **CI smoke test:** installs the lock, runs `pip check`, diffs the regenerated lock, and fails on deprecated usage.

**FA**
- **قفل وابستگی بک‌اند:** `requirements.in` منبع حقیقت است و `requirements.txt` یک قفل کامل پین‌شده با هش است (uv، پایتون ۳.۱۱).
- **حذف درایور تکراری:** فقط `psycopg2-binary` باقی ماند (مطابق URLهای `postgresql+psycopg2`).
- **مهاجرت به Pydantic v2:** همه اسکیماها به `ConfigDict`، `field_validator`/`model_validator`، `min_length` و `sqlalchemy.orm` منتقل شدند و هشدار منسوخ‌شدگی در import وجود ندارد.
- **پین کردن فرانت‌اند:** نسخه‌های دقیق (`next 14.2.35`، `react 18.3.1` و …)، `engines.node >= 20` و `.nvmrc` برابر ۲۰.
- **تست smoke در CI:** نصب قفل، اجرای `pip check`، مقایسه قفل بازتولیدشده و شکست در صورت استفاده منسوخ.

### Earlier performance series | سری بهبود کارایی (P0 → P2)

| Item | Change | تغییر |
| :--- | :--- | :--- |
| P0-1 | Licence cache + throttled watermark, single ASGI `SecurityMiddleware` | کش لایسنس + محدودسازی watermark و میدل‌ور ASGI واحد |
| P0-2 | `/tables/visual` read-only & bulk-loaded; new `/tables/summary` | `/tables/visual` فقط‌خواندنی و bulk؛ `/tables/summary` جدید |
| P0-3 | Dashboard aggregate service + cache, no request-path writes | سرویس aggregate داشبورد + کش، حذف نوشتن در مسیر درخواست |
| P0-4 | Single settings provider + backend settings cache | پرووایدر واحد تنظیمات + کش سمت بک‌اند |
| P1-1…P1-4 | Indexes, SQLite WAL, gzip, self-hosted font, dynamic imports, startup/packaging cleanup | ایندکس‌ها، WAL، gzip، فونت خودمیزبان، import پویا، پاک‌سازی استارت/بسته‌بندی |
| P2-1 | Repo hygiene (untrack `node_modules`, `.db`, `.lic`, etc.) | بهداشت مخزن (حذف ردگیری فایل‌های اضافی) |
| P2-2 | Dependency pinning + CI smoke | پین وابستگی‌ها + تست smoke در CI |

> **EN** — Historical `2.0.0` release introduced the per-person time-based pricing, `session_participants`, `game_session_segments`, `billing_service.py`, and the `/invoices` module.
> **FA** — نسخه `۲.۰.۰` قیمت‌گذاری زمانی هر نفر، `session_participants`، `game_session_segments`، `billing_service.py` و ماژول `/invoices` را معرفی کرد.

---

## 13. Additional Documentation | مستندات بیشتر

- [License Setup & Operations](docs/LICENSE_SETUP.md) — Ed25519 keys, activation, clock-tamper model.
- [Safe Update & Rollback Guide](docs/UPDATE_GUIDE.md) — backup, migrate, rollback.
- [Backup & Restore Audit](docs/BACKUP_PROCESS_AUDIT.md) — JSON backup coverage.
- [Financial Fields Reference](docs/FINANCIAL_FIELDS.md) — every money field and currency rules.
- [Performance Audit & Plan](docs/PERFORMANCE_AUDIT_AND_PLAN.md) — P0–P2 work items and benchmarks.
- [Render Deployment](RENDER_DEPLOYMENT_GUIDE.md) / [Render Guide](RENDER_GUIDE.md).
- [Windows Packaging](packaging/windows/README.md).

---

<div align="center">

**EN** — Built for boardgame cafés that bill by time, not by game. · **FA** — ساخته‌شده برای کافه‌های بردگیمی که بر اساس زمان صورت‌حساب می‌دهند، نه بازی.

</div>
