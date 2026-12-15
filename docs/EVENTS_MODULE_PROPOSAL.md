# Events & Occasions Module — Product and Technical Proposal

**Document date:** 2026-12-15  
**Status:** Proposed for product and engineering review  
**Owner:** Product / Engineering leadership  
**Target system:** Boardgame Café Management System (`boardgame-cafe`)  
**Decision requested:** Approve the module scope, the additive data model, and the phased delivery plan below.

---

## 1. Executive Summary

The current product already manages tables, reservations, game sessions, café orders, invoices, customers, inventory, staff, reports, audit logs, and backups. What it does **not** have is a first-class workflow for selling and operating **group occasions**: family reunions, birthday parties, private parties, tournaments, and other events.

Today these bookings are squeezed into the reservation form (one table, one time slot, free-text notes) or handled outside the system. That creates four business problems:

1. **Revenue leakage** — packages, deposits, add-ons, per-person charges, and tournament entry fees are not tracked in one place.
2. **Double-booking risk** — a five-table birthday party or a tournament cannot reserve multiple tables and boardgame copies atomically.
3. **Operational friction** — guest lists, check-in, tasks, deposits, balances, and tournament brackets live in chat messages or paper.
4. **Weak reporting** — management cannot measure event revenue, deposit collection, cancellations, table utilization, or tournament participation.

**Recommendation:** add a new **Events & Occasions** module as a modular-monolith domain inside the existing FastAPI + Next.js application. Do **not** create a separate service, and do **not** overload the existing `Reservation` model. Instead:

- Introduce an `Event` aggregate with an optional `Tournament` extension.
- Reuse existing `CafeTable`, `Reservation`, `Customer`, `Invoice`, `Payment`, `AuditLog`, and reporting infrastructure.
- Add a small set of additive tables and columns, with one Alembic migration.
- Keep the existing reservation flow intact; event table allocations create linked `Reservation` rows so the current calendar and conflict checks continue to work.
- Support package billing and normal session billing through an explicit `billing_mode`, so the system never double-charges a package event.
- Allow non-boardgame events in **Normal Cafe Mode** (also shown in the UI as Normal Café Mode); block only tournament and boardgame-dependent operations.

The module is a strong product fit because it increases average booking value, improves operational control, and creates a new reporting dimension without changing the core café workflow.

---

## 2. Product Scope

### 2.1 Goals

- Let staff create, quote, confirm, operate, and close group events from one screen.
- Reserve multiple tables and optionally boardgame copies with the same conflict protection used by reservations.
- Sell packages, per-person pricing, add-ons, deposits, and tournament entry fees.
- Track guests, RSVP status, check-in, tasks, and day-of notes.
- Manage simple tournaments with teams, matches, scores, and standings.
- Produce event revenue, deposit, cancellation, and utilization reports.
- Keep all new data inside the existing backup/restore, audit, permission, and deployment model.

### 2.2 Non-goals for the first release

- Online public booking pages or customer self-service portals.
- Online payment gateways, SMS/WhatsApp messaging, or email campaigns.
- Recurring event templates and automatic recurrence.
- Advanced tournament formats (double elimination, Swiss, multi-stage leagues) in the first release.
- Full catering inventory consumption automation; add-ons may reference inventory items, but automatic stock deduction can be a later phase.
- Multi-tenant or multi-branch event management.
- A separate microservice, message queue, or event-sourcing platform.

### 2.3 Personas and jobs to be done

| Persona | Job to be done | Primary screens |
|---|---|---|
| Café manager / CEO | Quote and confirm profitable events, control deposits, review event performance | Event detail, packages, reports |
| Event coordinator / staff | Build the event, assign tables, track guests and tasks, run the day | Event wizard, event detail, checklist |
| Salon staff | Capture an inquiry, hold tables, update guest list | Event list, event detail, reservations |
| Tournament organizer | Register teams, generate matches, enter scores, publish standings | Tournament tab |
| Accountant / manager | Record deposit and final payments, issue invoice, handle cancellation/refund | Billing tab, invoice |

### 2.4 Occasion types

Use one `Event` model with a controlled `event_type` value. Do not create separate tables per occasion type.

| `event_type` | Persian UI label | Typical configuration | Boardgame required? |
|---|---|---|---|
| `family_reunion` | دورهمی خانوادگی | Multiple tables, per-person package, food add-ons, guest groups | No |
| `birthday` | جشن تولد | Time slot, cake/decor add-ons, deposit, guest list | No |
| `party` | پارتی / جشن | Venue area or full venue, package, add-ons, deposit | No |
| `tournament` | تورنمنت | Boardgame, teams, bracket, entry fee, prize pool | Yes |
| `other` | رویداد عمومی | Manual charges and notes | Optional |

### 2.5 Event lifecycle

```text
Draft ──► Quoted ──► PendingDeposit ──► Confirmed ──► InProgress ──► Completed
  │          │              │               │              │
  └──────────┴──────────────┴───────────────┴──────────────┴──► Cancelled
                                                               └──► NoShow
```

| Status | Meaning | Table holds | Invoice |
|---|---|---|---|
| `Draft` | Internal draft; not yet offered | None | None |
| `Quoted` | Price and availability checked; offer sent | Optional short hold via Pending reservation | Optional draft invoice |
| `PendingDeposit` | Confirmed provisionally; deposit is due | Yes, as `Pending` reservations | Open invoice |
| `Confirmed` | Deposit paid or deposit not required | Yes, as `Confirmed` reservations | Open or partially paid invoice |
| `InProgress` | Event day has started | Yes, as `Active` reservations | Open invoice |
| `Completed` | Event finished and settled | Released; reservations `Completed` | Paid or closed invoice |
| `Cancelled` | Cancelled before or during event | Released; reservations `Cancelled` | Voided or adjusted invoice |
| `NoShow` | Organizer did not arrive | Released; reservations `No-show` | Cancellation/no-show policy applied |

Status changes must go through service methods, not arbitrary PATCH updates. The API exposes explicit actions such as `/confirm`, `/start`, `/complete`, and `/cancel`.

### 2.6 Core business rules

1. **One event can reserve many tables.** Every allocation is stored in `event_table_allocations` and mirrored to `reservations` with `reservations.event_id`.
2. **No silent overbooking.** Confirmation re-checks table, boardgame, and active-session conflicts inside one transaction.
3. **Prices are snapshotted.** Package and add-on prices are copied into `event_charges` at quote/confirmation time; later catalog edits do not change historical events.
4. **Deposits are payments against an event invoice.** Do not create a parallel payment ledger. Use existing `payments` rows and update invoice/event payment status.
5. **Package events do not create normal game sessions.** If `billing_mode = package`, the event invoice covers table/game time and no `GameSession` game-fee billing is started. If `billing_mode = session`, normal sessions are linked with `game_sessions.event_id`.
6. **Cancellation policy is explicit.** Store the policy text and cutoff hours on the event snapshot; compute refundable amount before recording a refund.
7. **Normal Café Mode is respected.** Family reunions, birthdays, and parties remain usable. Tournament and boardgame-allocation operations are blocked while Normal Café Mode is active.
8. **Every consequential action is audited.** Create, update, confirm, cancel, payment, refund, bracket generation, and match score changes write to `audit_logs`.

### 2.7 Billing modes

| `billing_mode` | Use case | Event invoice | Game sessions |
|---|---|---|---|
| `package` | Birthday, party, family reunion, package tournament | Package base + per-person + add-ons | Not created for included time |
| `session` | Event where guests pay normal per-person time | Add-ons / entry fee only | Normal sessions linked via `event_id` |
| `hybrid` | Package base plus extra-time session billing | Package base + add-ons | Linked sessions for extra time; later phase |

For the first release, implement `package` and `session`. Keep `hybrid` in the schema but hide it in the UI until the billing rules are validated.

---

## 3. Domain Model

### 3.1 Aggregate boundaries

```mermaid
flowchart LR
    Event["Event aggregate"] --> Tables["EventTableAllocation"]
    Event --> Games["EventBoardgameAllocation"]
    Event --> Guests["EventParticipant"]
    Event --> Charges["EventCharge"]
    Event --> Tasks["EventTask"]
    Event --> Invoice["Invoice (event_id)"]
    Event --> Tournament["Tournament (optional)"]
    Tournament --> Teams["TournamentTeam"]
    Teams --> Members["TournamentTeamMember"]
    Tournament --> Matches["TournamentMatch"]
    Event --> Reservations["Reservation (event_id)"]
    Reservations --> CafeTables["CafeTable"]
    Invoice --> Payments["Payment"]
    Event --> Refunds["EventRefund"]
```

### 3.2 Key design decisions

#### Decision 1: Event is the aggregate root, not Reservation

A reservation is a single table/time slot. An event has a commercial package, guests, tasks, deposits, and possibly a tournament. Making `Reservation` the root would force unrelated fields into a table already used by everyday bookings. Instead, `Event` owns the business workflow and creates linked reservations for physical table occupancy.

#### Decision 2: Reuse physical resources, not their workflows

- Tables come from `CafeTable`.
- Conflict detection reuses and extends `backend/app/services/reservation_service.py`.
- Boardgames come from `Boardgame`.
- Customers come from `Customer`.
- Money reuses `Invoice` and `Payment`.
- Audit reuses `AuditLog`.
- Backup reuses the registry in `backend/app/api/v1/backup.py`.

#### Decision 3: One Event model with an optional Tournament extension

Birthday parties and tournaments share 80% of their workflow: organizer, time, tables, guests, charges, deposit, tasks, and reporting. The tournament-specific part is a one-to-one extension (`tournaments.event_id` unique) with teams and matches. This avoids duplicated event tables and keeps the UI coherent.

#### Decision 4: Separate event catalog from game services

`GameServiceItem` in `backend/app/models/game_service.py` represents boardgame services such as Mafia admission or game hosting. Event packages and add-ons are commercial products with different rules (per-person pricing, deposits, minimum guests, cancellation policy). Create `event_packages` and `event_addons` instead of abusing `game_service_items`.

#### Decision 5: Explicit event revenue on invoices

Do not classify event package charges as `game_service` or `product`:

- `game_service` affects boardgame team-share calculations and Normal Café Mode.
- `product` affects inventory/recipe processing and café sales.

Add `invoices.event_fee` and allow `invoice_items.item_type = 'event'`. Update the invoice renderer, grouping service, dashboard, and reports to treat event revenue as its own category.

---

## 4. Data Model

### 4.1 Existing table changes (additive only)

| Table | Column | Type | Purpose |
|---|---|---|---|
| `reservations` | `event_id` | `INTEGER NULL`, FK `events.id` ON DELETE SET NULL, indexed | Links event-originated table holds to the event |
| `game_sessions` | `event_id` | `INTEGER NULL`, FK `events.id` ON DELETE SET NULL, indexed | Links normal session billing to an event when `billing_mode = session` |
| `invoices` | `event_id` | `INTEGER NULL`, FK `events.id` ON DELETE SET NULL, indexed | Links the event invoice to the event |
| `invoices` | `event_fee` | `FLOAT NOT NULL DEFAULT 0` | Event package/add-on revenue, separate from game and café fees |
| `orders` | `event_id` | `INTEGER NULL`, FK `events.id` ON DELETE SET NULL, indexed | Attributes ad-hoc café orders to an event |

No existing column is renamed or removed. Existing rows remain valid with `NULL` event links and zero event fee.

### 4.2 New tables

#### `event_packages`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `name` | String(120) | Unique display name |
| `event_type` | String(30) NULL | Null means applicable to all types |
| `description` | Text NULL | |
| `base_price` | Float default 0 | Toman |
| `per_person_price` | Float default 0 | Toman |
| `min_people` | Integer default 1 | |
| `max_people` | Integer NULL | |
| `included_hours` | Float default 2 | |
| `included_tables` | Integer default 1 | |
| `deposit_percent` | Float default 30 | 0–100 |
| `cancellation_policy` | Text NULL | Human-readable policy snapshot source |
| `is_active` | Boolean default true | |
| `created_at`, `updated_at` | DateTime | |

#### `event_addons`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `name` | String(120) | |
| `category` | String(50) | `cake`, `decoration`, `host`, `equipment`, `tournament`, `other` |
| `description` | String(255) NULL | |
| `price` | Float default 0 | Toman |
| `unit` | String(30) default `item` | `item`, `person`, `hour`, `table` |
| `inventory_item_id` | Integer NULL, FK `inventory_items.id` ON DELETE SET NULL | Optional future stock link |
| `is_active` | Boolean default true | |
| `created_at`, `updated_at` | DateTime | |

#### `event_package_addons`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `package_id` | Integer FK `event_packages.id` ON DELETE CASCADE | |
| `addon_id` | Integer FK `event_addons.id` ON DELETE RESTRICT | |
| `quantity` | Integer default 1 | |
| `is_included` | Boolean default true | Included in base price or optional |

Unique constraint: `(package_id, addon_id)`.

#### `events`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_code` | String(40) unique, indexed | Human-readable code, e.g. `EVT-2026-000123` |
| `title` | String(150) | |
| `event_type` | String(30), indexed | `family_reunion`, `birthday`, `party`, `tournament`, `other` |
| `status` | String(30), indexed | Lifecycle status |
| `billing_mode` | String(20) default `package` | `package`, `session`, `hybrid` |
| `organizer_customer_id` | Integer NULL, FK `customers.id` ON DELETE SET NULL | |
| `organizer_name` | String(100) | Snapshot for guest/contact display |
| `organizer_phone` | String(20) | |
| `start_time`, `end_time` | DateTime, indexed | Tehran wall-clock time, consistent with reservations |
| `expected_guests` | Integer default 1 | Quote basis |
| `confirmed_guests` | Integer default 0 | RSVP basis |
| `actual_guests` | Integer default 0 | Final basis |
| `billable_guests` | Integer default 0 | Snapshot used for pricing |
| `package_id` | Integer NULL, FK `event_packages.id` ON DELETE SET NULL | |
| `package_name_snapshot` | String(120) NULL | |
| `base_price_snapshot` | Float default 0 | |
| `per_person_price_snapshot` | Float default 0 | |
| `quoted_total` | Float default 0 | |
| `final_total` | Float default 0 | |
| `deposit_required` | Float default 0 | |
| `deposit_paid` | Float default 0 | |
| `balance_due_at` | DateTime NULL | |
| `payment_status` | String(20) default `unpaid` | `unpaid`, `partial`, `paid`, `refunded`, `voided` |
| `venue_mode` | String(20) default `selected_tables` | `selected_tables`, `table_group`, `full_venue` |
| `assigned_staff_user_id` | Integer NULL, FK `users.id` ON DELETE SET NULL | Event owner/coordinator |
| `primary_boardgame_id` | Integer NULL, FK `boardgames.id` ON DELETE SET NULL | Tournament/main game |
| `notes` | Text NULL | Customer-facing notes |
| `internal_notes` | Text NULL | Staff-only notes |
| `cancellation_reason` | String(255) NULL | |
| `created_by_id` | Integer NULL, FK `users.id` ON DELETE SET NULL | |
| `created_at`, `updated_at` | DateTime | |
| `confirmed_at`, `started_at`, `completed_at`, `cancelled_at` | DateTime NULL | |

Indexes: `(status, start_time)`, `(event_type, start_time)`, `(organizer_customer_id)`, `(event_code)`.

#### `event_table_allocations`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_id` | Integer FK `events.id` ON DELETE CASCADE, indexed | |
| `table_id` | Integer FK `cafe_tables.id` ON DELETE RESTRICT, indexed | |
| `role` | String(30) default `guest` | `main`, `guest`, `tournament`, `buffet`, `overflow` |
| `reservation_id` | Integer NULL, FK `reservations.id` ON DELETE SET NULL | Mirrored reservation |
| `notes` | String(255) NULL | |
| `created_at` | DateTime | |

Unique constraint: `(event_id, table_id)`.

#### `event_boardgame_allocations`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_id` | Integer FK `events.id` ON DELETE CASCADE, indexed | |
| `boardgame_id` | Integer FK `boardgames.id` ON DELETE RESTRICT, indexed | |
| `quantity` | Integer default 1 | Physical copies |
| `reserved_from`, `reserved_to` | DateTime | Usually event start/end |
| `notes` | String(255) NULL | |
| `created_at` | DateTime | |

Unique constraint: `(event_id, boardgame_id)`.

#### `event_participants`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_id` | Integer FK `events.id` ON DELETE CASCADE, indexed | |
| `customer_id` | Integer NULL, FK `customers.id` ON DELETE SET NULL | |
| `name` | String(100) | |
| `phone` | String(20) NULL | |
| `group_label` | String(80) NULL | Family/household/team label |
| `party_size` | Integer default 1 | For household invites |
| `rsvp_status` | String(20) default `invited` | `invited`, `confirmed`, `declined`, `attended`, `no_show` |
| `seating_table_id` | Integer NULL, FK `cafe_tables.id` ON DELETE SET NULL | Optional seat assignment |
| `checked_in_at`, `checked_out_at` | DateTime NULL | |
| `notes` | String(255) NULL | |
| `created_at`, `updated_at` | DateTime | |

#### `event_charges`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_id` | Integer FK `events.id` ON DELETE CASCADE, indexed | |
| `charge_type` | String(30) | `package_base`, `per_person`, `addon`, `tournament_entry`, `manual`, `adjustment` |
| `description` | String(150) | Snapshot title |
| `quantity` | Float default 1 | |
| `unit_price` | Float default 0 | Toman |
| `total_price` | Float default 0 | Signed for adjustments |
| `package_id` | Integer NULL, FK `event_packages.id` ON DELETE SET NULL | |
| `addon_id` | Integer NULL, FK `event_addons.id` ON DELETE SET NULL | |
| `is_taxable` | Boolean default true | |
| `is_auto_generated` | Boolean default false | |
| `notes` | Text NULL | |
| `created_at` | DateTime | |

#### `event_tasks`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_id` | Integer FK `events.id` ON DELETE CASCADE, indexed | |
| `title` | String(150) | |
| `description` | Text NULL | |
| `due_at` | DateTime NULL | |
| `assigned_user_id` | Integer NULL, FK `users.id` ON DELETE SET NULL | |
| `status` | String(20) default `todo` | `todo`, `in_progress`, `done`, `cancelled` |
| `priority` | String(20) default `normal` | `low`, `normal`, `high`, `urgent` |
| `completed_at` | DateTime NULL | |
| `created_by_id` | Integer NULL, FK `users.id` ON DELETE SET NULL | |
| `created_at`, `updated_at` | DateTime | |

#### `event_refunds`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_id` | Integer FK `events.id` ON DELETE RESTRICT, indexed | |
| `invoice_id` | Integer NULL, FK `invoices.id` ON DELETE SET NULL | |
| `payment_id` | Integer NULL, FK `payments.id` ON DELETE SET NULL | |
| `amount` | Float | Positive refund amount |
| `reason` | String(255) | |
| `method` | String(50) | Reuse payment method codes |
| `approved_by_id` | Integer NULL, FK `users.id` ON DELETE SET NULL | |
| `created_at` | DateTime | |

#### `tournaments`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `event_id` | Integer unique, FK `events.id` ON DELETE CASCADE | One tournament per event |
| `format` | String(30) | `single_elimination`, `round_robin`, `double_elimination`, `swiss` |
| `boardgame_id` | Integer NULL, FK `boardgames.id` ON DELETE SET NULL | |
| `max_participants` | Integer NULL | |
| `team_size` | Integer default 1 | 1 for individual, 2+ for team events |
| `best_of` | Integer default 1 | Match length |
| `rounds_count` | Integer NULL | For round robin/Swiss |
| `scoring_win` | Float default 3 | |
| `scoring_draw` | Float default 1 | |
| `scoring_loss` | Float default 0 | |
| `tiebreaker` | String(50) default `points_diff` | `points_diff`, `head_to_head`, `wins` |
| `entry_fee` | Float default 0 | Informational; billing uses `event_charges` |
| `prize_pool` | Float default 0 | Informational/expense basis |
| `status` | String(30) default `draft` | `draft`, `registration_open`, `registration_closed`, `in_progress`, `completed`, `cancelled` |
| `rules_notes` | Text NULL | |
| `created_at`, `updated_at` | DateTime | |

#### `tournament_teams`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `tournament_id` | Integer FK `tournaments.id` ON DELETE CASCADE, indexed | |
| `name` | String(100) | |
| `captain_participant_id` | Integer NULL, FK `event_participants.id` ON DELETE SET NULL | |
| `seed` | Integer NULL | |
| `status` | String(20) default `registered` | `registered`, `checked_in`, `withdrawn`, `disqualified` |
| `placement` | Integer NULL | Final rank |
| `points` | Float default 0 | Standings cache |
| `notes` | String(255) NULL | |
| `created_at`, `updated_at` | DateTime | |

Unique constraint: `(tournament_id, name)`.

#### `tournament_team_members`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `team_id` | Integer FK `tournament_teams.id` ON DELETE CASCADE, indexed | |
| `participant_id` | Integer FK `event_participants.id` ON DELETE CASCADE, indexed | |
| `is_captain` | Boolean default false | |

Unique constraint: `(team_id, participant_id)`.

#### `tournament_matches`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `tournament_id` | Integer FK `tournaments.id` ON DELETE CASCADE, indexed | |
| `round_number` | Integer | |
| `match_number` | Integer | |
| `bracket_side` | String(20) default `winners` | `winners`, `losers`, `grand_final`, `round_robin` |
| `team_a_id`, `team_b_id` | Integer NULL, FK `tournament_teams.id` ON DELETE SET NULL | |
| `table_id` | Integer NULL, FK `cafe_tables.id` ON DELETE SET NULL | |
| `scheduled_at` | DateTime NULL | |
| `status` | String(20) default `scheduled` | `scheduled`, `in_progress`, `completed`, `bye`, `cancelled` |
| `score_a`, `score_b` | Float NULL | |
| `winner_team_id` | Integer NULL, FK `tournament_teams.id` ON DELETE SET NULL | |
| `notes` | String(255) NULL | |
| `created_at`, `updated_at` | DateTime | |

Unique constraint: `(tournament_id, round_number, match_number)`.

### 4.3 Entity relationship overview

```mermaid
erDiagram
    EVENTS ||--o{ EVENT_TABLE_ALLOCATIONS : reserves
    EVENTS ||--o{ EVENT_BOARDGAME_ALLOCATIONS : reserves
    EVENTS ||--o{ EVENT_PARTICIPANTS : invites
    EVENTS ||--o{ EVENT_CHARGES : prices
    EVENTS ||--o{ EVENT_TASKS : plans
    EVENTS ||--o| TOURNAMENTS : extends
    EVENTS ||--o{ RESERVATIONS : mirrors
    EVENTS ||--o| INVOICES : bills
    EVENT_PACKAGES ||--o{ EVENTS : templates
    EVENT_PACKAGES ||--o{ EVENT_PACKAGE_ADDONS : includes
    EVENT_ADDONS ||--o{ EVENT_PACKAGE_ADDONS : included_in
    TOURNAMENTS ||--o{ TOURNAMENT_TEAMS : registers
    TOURNAMENT_TEAMS ||--o{ TOURNAMENT_TEAM_MEMBERS : contains
    TOURNAMENTS ||--o{ TOURNAMENT_MATCHES : schedules
    INVOICES ||--o{ PAYMENTS : paid_by
    EVENTS ||--o{ EVENT_REFUNDS : refunds
```

### 4.4 Money and time conventions

- **Money:** follow the existing invoice convention: `Float` in Toman, rounded to integer Toman at payment boundaries. Do not introduce a different currency model in this module.
- **Time:** follow `backend/app/services/reservation_service.py`: store Tehran wall-clock time as naive `DateTime` (`GMT+03:30`). Reuse `to_tehran_naive()` and `now_tehran_naive()`.
- **Dates in UI:** Jalali display via existing `frontend/src/lib/jalali.ts` and `ShamsiDateTimePicker`.
- **Status values:** use explicit strings validated by Pydantic `Literal` types, not database enums, to preserve SQLite/PostgreSQL portability.

---

## 5. API Design

### 5.1 Conventions

- Prefix: `/api/v1`, consistent with `backend/app/api/v1/__init__.py`.
- Plural resource names, kebab-case for multi-word paths.
- Pydantic v2 request/response schemas in `backend/app/schemas/event.py` and `backend/app/schemas/tournament.py`.
- Thin API handlers; state transitions and conflict checks live in services.
- Return standard HTTP status codes: `201` create, `200` read/update/action, `400` validation/conflict, `403` permission, `404` missing, `409` state conflict.
- Pagination for lists: `page`, `per_page` (default 20, max 100), plus `meta` or existing project list conventions.

### 5.2 Event endpoints

| Method | Path | Purpose | Permission |
|---|---|---|---|
| `GET` | `/api/v1/events` | List/filter events | `require_salon_or_above` |
| `POST` | `/api/v1/events` | Create draft event | `require_salon_or_above` |
| `GET` | `/api/v1/events/{event_id}` | Event detail with allocations, guests, charges, invoice summary | `require_salon_or_above` |
| `PATCH` | `/api/v1/events/{event_id}` | Update non-status fields | `require_salon_or_above` |
| `DELETE` | `/api/v1/events/{event_id}` | Delete only `Draft`/`Quoted` events | `require_manager_or_admin` |
| `GET` | `/api/v1/events/availability` | Check table/boardgame availability for a time range | `require_salon_or_above` |
| `GET` | `/api/v1/events/calendar` | Calendar range query | `require_salon_or_above` |
| `POST` | `/api/v1/events/{event_id}/quote` | Recalculate quote and mark `Quoted` | `require_manager_or_admin` |
| `POST` | `/api/v1/events/{event_id}/confirm` | Re-check conflicts, create reservations/invoice, mark `PendingDeposit`/`Confirmed` | `require_manager_or_admin` |
| `POST` | `/api/v1/events/{event_id}/start` | Mark `InProgress`, activate linked reservations | `require_staff_or_above` |
| `POST` | `/api/v1/events/{event_id}/complete` | Mark `Completed`, finalize totals, release reservations | `require_staff_or_above` |
| `POST` | `/api/v1/events/{event_id}/cancel` | Cancel event, release reservations, apply policy | `require_manager_or_admin` |
| `POST` | `/api/v1/events/{event_id}/no-show` | Mark `NoShow` | `require_manager_or_admin` |

### 5.3 Allocation, guest, charge, and task endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/events/{event_id}/tables` | Add table allocation(s) |
| `DELETE` | `/api/v1/events/{event_id}/tables/{table_id}` | Remove a table allocation |
| `POST` | `/api/v1/events/{event_id}/boardgames` | Add boardgame allocation(s) |
| `DELETE` | `/api/v1/events/{event_id}/boardgames/{allocation_id}` | Remove a boardgame allocation |
| `GET` | `/api/v1/events/{event_id}/participants` | List guests/players |
| `POST` | `/api/v1/events/{event_id}/participants` | Add guest/player |
| `PATCH` | `/api/v1/events/{event_id}/participants/{participant_id}` | Update RSVP, group, seating, notes |
| `DELETE` | `/api/v1/events/{event_id}/participants/{participant_id}` | Remove participant |
| `POST` | `/api/v1/events/{event_id}/participants/{participant_id}/check-in` | Check in guest |
| `GET` | `/api/v1/events/{event_id}/charges` | List charges |
| `POST` | `/api/v1/events/{event_id}/charges` | Add manual charge/adjustment |
| `PATCH` | `/api/v1/events/{event_id}/charges/{charge_id}` | Edit manual charge |
| `DELETE` | `/api/v1/events/{event_id}/charges/{charge_id}` | Remove manual charge |
| `GET` | `/api/v1/events/{event_id}/tasks` | List checklist |
| `POST` | `/api/v1/events/{event_id}/tasks` | Add task |
| `PATCH` | `/api/v1/events/{event_id}/tasks/{task_id}` | Update task |
| `DELETE` | `/api/v1/events/{event_id}/tasks/{task_id}` | Delete task |

### 5.4 Billing endpoints

| Method | Path | Purpose | Permission |
|---|---|---|---|
| `GET` | `/api/v1/events/{event_id}/invoice` | Get or preview event invoice | `require_salon_or_above` |
| `POST` | `/api/v1/events/{event_id}/invoice/refresh` | Regenerate invoice lines from charges | `require_manager_or_admin` |
| `POST` | `/api/v1/events/{event_id}/payments` | Record deposit or partial/final payment | `require_manager_or_admin` |
| `POST` | `/api/v1/events/{event_id}/refunds` | Record cancellation/no-show refund | `require_manager_or_admin` |

Payment request example:

```json
{
  "amount": 5000000,
  "payment_method": "card",
  "reference_code": "POS-88421",
  "notes": "Deposit for birthday package",
  "idempotency_key": "evt-123-deposit-1"
}
```

The service must:

1. Lock the event row.
2. Ensure the event is in a payable state.
3. Ensure `amount > 0` and `amount <= outstanding_balance`.
4. Validate the payment method through the existing payment-method service.
5. Insert a `payments` row against the event invoice.
6. Update invoice `payment_status` and event `deposit_paid` / `payment_status`.
7. Write an audit entry.

### 5.5 Catalog endpoints

| Method | Path | Purpose | Permission |
|---|---|---|---|
| `GET` | `/api/v1/event-packages` | List active packages | `require_salon_or_above` |
| `POST` | `/api/v1/event-packages` | Create package | `require_manager_or_admin` |
| `PATCH` | `/api/v1/event-packages/{package_id}` | Update package | `require_manager_or_admin` |
| `DELETE` | `/api/v1/event-packages/{package_id}` | Deactivate package | `require_manager_or_admin` |
| `GET` | `/api/v1/event-addons` | List active add-ons | `require_salon_or_above` |
| `POST` | `/api/v1/event-addons` | Create add-on | `require_manager_or_admin` |
| `PATCH` | `/api/v1/event-addons/{addon_id}` | Update add-on | `require_manager_or_admin` |
| `DELETE` | `/api/v1/event-addons/{addon_id}` | Deactivate add-on | `require_manager_or_admin` |

### 5.6 Tournament endpoints

| Method | Path | Purpose | Permission |
|---|---|---|---|
| `GET` | `/api/v1/events/{event_id}/tournament` | Get tournament config | `require_salon_or_above` |
| `PUT` | `/api/v1/events/{event_id}/tournament` | Create/update tournament config | `require_manager_or_admin` |
| `POST` | `/api/v1/events/{event_id}/tournament/teams` | Register team/player | `require_salon_or_above` |
| `PATCH` | `/api/v1/events/{event_id}/tournament/teams/{team_id}` | Update team/seed/status | `require_salon_or_above` |
| `DELETE` | `/api/v1/events/{event_id}/tournament/teams/{team_id}` | Remove team | `require_manager_or_admin` |
| `POST` | `/api/v1/events/{event_id}/tournament/generate` | Generate single-elimination or round-robin matches | `require_manager_or_admin` |
| `GET` | `/api/v1/events/{event_id}/tournament/matches` | List matches | `require_salon_or_above` |
| `PATCH` | `/api/v1/events/{event_id}/tournament/matches/{match_id}` | Enter score/status/table | `require_staff_or_above` |
| `GET` | `/api/v1/events/{event_id}/tournament/standings` | Compute standings | `require_salon_or_above` |

### 5.7 Reporting endpoints

| Method | Path | Purpose | Permission |
|---|---|---|---|
| `GET` | `/api/v1/reports/events` | Event revenue, deposits, balances, cancellations, utilization | `require_manager_or_admin` |
| `GET` | `/api/v1/reports/events/export/excel` | Excel export (phase 2) | `require_manager_or_admin` |

### 5.8 Permission matrix

| Capability | Admin | Manager | Staff | Salon |
|---|---:|---:|---:|---:|
| View events/calendar | Yes | Yes | Yes | Yes |
| Create/edit draft event | Yes | Yes | Yes | Yes |
| Manage participants/check-in | Yes | Yes | Yes | Yes |
| Manage table allocations | Yes | Yes | Yes | Yes |
| Manage tasks | Yes | Yes | Yes | Yes |
| Manage packages/add-ons | Yes | Yes | No | No |
| Edit charges/quote | Yes | Yes | No | No |
| Confirm/cancel/no-show | Yes | Yes | No | No |
| Record payments/refunds | Yes | Yes | No | No |
| Start/complete event day | Yes | Yes | Yes | No |
| Tournament setup/bracket | Yes | Yes | No | No |
| Enter match scores | Yes | Yes | Yes | No |
| Delete draft event | Yes | Yes | No | No |

This matrix follows the existing role dependencies in `backend/app/api/deps.py`: `require_salon_or_above`, `require_staff_or_above`, and `require_manager_or_admin`.

### 5.9 Example create request

```json
{
  "title": "Birthday of Sara",
  "event_type": "birthday",
  "billing_mode": "package",
  "organizer_name": "Ali Rezaei",
  "organizer_phone": "09121234567",
  "start_time": "2026-12-20T18:00:00+03:30",
  "end_time": "2026-12-20T21:00:00+03:30",
  "expected_guests": 14,
  "package_id": 3,
  "table_ids": [4, 5, 6],
  "addon_selections": [
    { "addon_id": 1, "quantity": 1 },
    { "addon_id": 2, "quantity": 2 }
  ],
  "notes": "Cake at 19:30"
}
```

The service returns a draft event with calculated charges and an availability summary. Confirmation is a separate action so staff can review conflicts and deposit terms first.

---

## 6. Frontend UX

### 6.1 Navigation

Add a main navigation item in `frontend/src/components/Sidebar.tsx`:

- Label: **رویدادها و مناسبت‌ها**
- Icon: `🎉`
- Route: `/events`
- Position: after `/reservations`

Add the same item to `frontend/src/components/MobileBottomNav.tsx` where space allows, or expose it from the reservations/events hub on mobile. Update `frontend/src/lib/auth.ts` so the `salon` role can access `/events` (read/create/update only at the API layer).

### 6.2 Pages

| Route | Purpose |
|---|---|
| `/events` | Event list, filters, today/upcoming cards, quick create |
| `/events/new` | Four-step event wizard |
| `/events/[id]` | Event workspace with tabs |
| `/events/calendar` | Month/week calendar with Jalali dates |
| `/events/packages` | Package and add-on catalog (manager/admin) |
| `/events/[id]/tournament` | Bracket, matches, standings (or tab inside detail) |

### 6.3 Event list

- KPI strip: today's events, upcoming events, deposits due, open balances.
- Filters: type, status, date range, organizer phone, table, text search.
- Toggle between list and calendar.
- Each row shows: event code, title, type badge, date/time, guest count, tables, status, payment status, balance.
- Quick actions: open, confirm, record payment, cancel (permission-aware).

### 6.4 Event wizard

1. **Occasion** — type, title, organizer, phone, date/time, expected guests, billing mode.
2. **Venue** — table group or multi-select tables, optional boardgame allocation, assigned staff.
3. **Package** — package, add-ons, manual charges, live price preview.
4. **Review** — conflict summary, deposit required, cancellation policy, save draft or request confirmation.

Use `ShamsiDateTimePicker` for date/time. Show Tehran time explicitly, consistent with `frontend/src/app/reservations/page.tsx`.

### 6.5 Event detail workspace

Tabs:

- **Overview** — status stepper, countdown, organizer, venue, staff, notes.
- **Guests** — participant list, RSVP, party size, group label, check-in.
- **Tables & Games** — allocated tables, linked reservations, boardgame copies, conflict status.
- **Billing** — charges, quoted total, deposit paid, balance, invoice link, record payment/refund.
- **Checklist** — tasks with due dates and assignees.
- **Tournament** — only for `event_type = tournament`: teams, bracket, matches, standings.

### 6.6 Calendar

- Month and week views.
- Jalali date labels.
- Event chips colored by type/status.
- Click a chip to open event detail; click an empty slot to start the wizard with date/time prefilled.
- Use `useVisibilityPolling` from `frontend/src/lib/useVisibilityPolling.ts`; do not poll every second.

### 6.7 Tournament board

- Single-elimination bracket rendered with CSS grid/flex; no heavy bracket library.
- Round-robin table view with standings.
- Match card: teams, table, time, status, score inputs, winner highlight.
- Score update calls `PATCH /events/{id}/tournament/matches/{match_id}` and refreshes standings.

### 6.8 Reservations and tables integration

- In `frontend/src/app/reservations/page.tsx`, show an **Event** badge on reservations with `event_id` and link to `/events/{event_id}`.
- In `frontend/src/app/tables/page.tsx`, show an event badge/tooltip on table cards whose reservation belongs to an event.
- Do not remove or replace the existing reservation creation flow.

### 6.9 Frontend API and types

- Add `api.events`, `api.eventPackages`, `api.eventAddons`, and `api.tournaments` namespaces to `frontend/src/lib/api.ts`.
- Add TypeScript interfaces to `frontend/src/types/index.ts`.
- Reuse `request()` helper, auth token handling, toast notifications, currency formatting, Jalali helpers, and existing Tailwind design tokens.

---

## 7. Integration Plan

### 7.1 Reservations and conflict detection

Files:

- `backend/app/models/reservation.py`
- `backend/app/api/v1/reservations.py`
- `backend/app/services/reservation_service.py`
- `frontend/src/app/reservations/page.tsx`

Changes:

1. Add `reservations.event_id`.
2. Extend `find_reservation_conflicts()` to optionally include event boardgame allocations.
3. Add `check_event_availability()` in `event_service.py` that:
   - locks requested tables in ascending ID order,
   - checks overlapping `Reservation` rows,
   - checks active `GameSession` rows when the event overlaps current time,
   - checks boardgame reservations, event allocations, and active sessions,
   - validates capacity against expected guests and returns warnings.
4. On `confirm`, create one `Reservation` per allocated table with:
   - `event_id`, organizer name/phone, `number_of_people` split or estimated per table,
   - status `Pending` for `PendingDeposit`, `Confirmed` for `Confirmed`,
   - notes prefixed with event code/title.
5. On event update, synchronize linked reservations in the same transaction.
6. On cancel/no-show/complete, update linked reservations to `Cancelled`/`No-show`/`Completed`.

### 7.2 Tables and sessions

Files:

- `backend/app/models/table.py`
- `backend/app/models/session.py`
- `backend/app/api/v1/tables.py`
- `backend/app/api/v1/sessions.py`

Changes:

- Tables remain the source of physical capacity.
- Add `game_sessions.event_id` for `billing_mode = session`.
- When starting a session from the event detail, prefill table, boardgame, customer, and event link.
- Do not create `GameSession` rows for `billing_mode = package`; event package charges cover the included time.
- Add event badge data to table visual/summary responses where cheap and useful.

### 7.3 Invoices, payments, and refunds

Files:

- `backend/app/models/invoice.py`
- `backend/app/api/v1/invoices.py`
- `backend/app/services/payment_allocation_service.py`
- `backend/app/services/order_grouping_service.py`
- `backend/app/services/invoice_renderer.py`
- `frontend/src/app/invoices/page.tsx`
- `frontend/src/components/invoices/InvoicePrintModals.tsx`

Changes:

1. Add `invoices.event_id` and `invoices.event_fee`.
2. Allow `invoice_items.item_type = 'event'`.
3. Generate event invoice lines from `event_charges` with snapshotted titles/prices.
4. Extend `order_grouping_service.group_invoice_items_for_display()` so `event` rows are never merged with `product` or `game_service` rows.
5. Extend invoice renderer and print modals to show an **Event charges** section.
6. Add a partial-payment helper for event deposits. Existing full-settlement logic remains unchanged.
7. Record refunds in `event_refunds`; update invoice/event payment status and write audit logs.
8. Ensure event invoice totals do not pollute boardgame team-share or café inventory processing.

### 7.4 Orders and inventory

Files:

- `backend/app/models/order.py`
- `backend/app/api/v1/orders.py`
- `backend/app/services/inventory_service.py`

Changes:

- Add optional `orders.event_id` to attribute ad-hoc café orders to an event.
- Keep event package charges on the event invoice; do not duplicate them as product orders.
- For add-ons linked to `inventory_items`, defer automatic stock deduction to phase 2. The first release stores the link and displays it for manual verification.

### 7.5 Customers and loyalty

Files:

- `backend/app/models/customer.py`
- `backend/app/api/v1/customers.py`

Changes:

- Link organizer and participants to existing customers by phone where possible.
- Award loyalty points once on the paid event invoice to the organizer customer, using the existing points-award rate.
- Do not award points again when a linked session invoice is paid for the same package event.
- Update customer visit/spending statistics on event completion only through the existing customer statistics service.

### 7.6 Reports and dashboard

Files:

- `backend/app/api/v1/reports.py`
- `backend/app/services/dashboard_service.py`
- `backend/app/schemas/report.py`
- `frontend/src/app/reports/page.tsx`
- `frontend/src/app/page.tsx`

Changes:

- Add `GET /api/v1/reports/events` with:
  - total events, completed events, cancellation/no-show rate,
  - event revenue, deposits collected, outstanding balances,
  - revenue by event type,
  - average guests and average revenue per event,
  - table-hours reserved by events,
  - tournament participation and match completion.
- Add dashboard cards: today's events, upcoming events, deposits due, open event balances.
- Extend dashboard cache fingerprint with event count/max updated timestamp.

### 7.7 Audit

Use existing `log_action()` from `backend/app/services/audit_service.py`.

Recommended action names:

- `CREATE_EVENT`, `UPDATE_EVENT`, `DELETE_EVENT`
- `QUOTE_EVENT`, `CONFIRM_EVENT`, `START_EVENT`, `COMPLETE_EVENT`, `CANCEL_EVENT`, `EVENT_NO_SHOW`
- `ADD_EVENT_TABLE`, `REMOVE_EVENT_TABLE`, `ADD_EVENT_BOARDGAME`
- `ADD_EVENT_PARTICIPANT`, `CHECK_IN_EVENT_PARTICIPANT`
- `ADD_EVENT_CHARGE`, `UPDATE_EVENT_CHARGE`
- `RECORD_EVENT_PAYMENT`, `REFUND_EVENT_PAYMENT`
- `CREATE_TOURNAMENT`, `GENERATE_TOURNAMENT_MATCHES`, `UPDATE_TOURNAMENT_MATCH`

### 7.8 Backup and restore

File: `backend/app/api/v1/backup.py`

All new tables must be added to `MODELS_IN_ORDER` in FK-safe order. Recommended order:

1. `event_packages`
2. `event_addons`
3. `event_package_addons`
4. `events`
5. `event_table_allocations`
6. `event_boardgame_allocations`
7. `event_participants`
8. `event_charges`
9. `event_tasks`
10. `tournaments`
11. `tournament_teams`
12. `tournament_team_members`
13. `tournament_matches`
14. `event_refunds` (after `invoices` and `payments`)

`events` must appear before `reservations` and `invoices` because both gain `event_id`. The existing `verify_registry_coverage()` test must pass after adding the models.

### 7.9 Normal Café Mode

Files:

- `backend/app/services/cafe_mode_service.py`
- `backend/app/core/security_middleware.py`
- `frontend/src/lib/cafeMode.ts`

Rules:

- Do **not** add `/api/v1/events` to `BLOCKED_API_PREFIXES`.
- Allow family reunions, birthdays, parties, and general events in Normal Café Mode.
- Block only:
  - tournament creation/generation and boardgame allocation endpoints,
  - event boardgame selection in the UI,
  - tournament report sections.
- Implement the block in `event_service` and `tournament_service` using `is_normal_cafe_mode(db)`, and mirror it in the frontend by hiding boardgame/tournament controls.
- `event_packages` and `event_addons` remain available because they are commercial event products, not boardgame services.

### 7.10 License, auth, and Google Sheets

- **License:** no license schema change. Events are part of the base product. If the company later sells feature tiers, add an `events` feature flag to license validation.
- **Auth:** reuse JWT and role dependencies. Update frontend route guards for the `salon` role.
- **Google Sheets:** the current sync is boardgame-focused. Do not add event tables to two-way sync in the first release. Add a read-only event export later if operators request it.

---

## 8. Migration Plan

### 8.1 Alembic migration

Create `backend/alembic/versions/022_events_module.py` with:

- `revision = "022_events_module"`
- `down_revision = "021_kitchen_ticket_per_printer_snapshots"`

Upgrade steps:

1. Inspect existing tables/columns for idempotency, matching the style of `021_kitchen_ticket_per_printer_snapshots.py`.
2. Create catalog tables: `event_packages`, `event_addons`, `event_package_addons`.
3. Create `events`.
4. Create allocation/participant/charge/task tables.
5. Create tournament tables.
6. Add nullable `event_id` columns to `reservations`, `game_sessions`, `invoices`, `orders`.
7. Add `invoices.event_fee` with default `0`.
8. Create indexes and unique constraints.
9. Create `event_refunds` after `invoices` and `payments` exist.

Downgrade steps:

1. Drop `event_refunds`.
2. Drop tournament tables.
3. Drop event child tables.
4. Drop `events` and catalog tables.
5. Drop added columns from existing tables.

### 8.2 Local and packaged Windows bootstrap

File: `backend/init_db.py`

- `Base.metadata.create_all()` will create missing event tables automatically.
- Add the new columns on existing tables to `_ADDED_COLUMNS` so local SQLite and packaged Windows installations receive them without Alembic:
  - `reservations.event_id`
  - `game_sessions.event_id`
  - `invoices.event_id`
  - `invoices.event_fee`
  - `orders.event_id`

### 8.3 Backfill

No data backfill is required:

- Existing reservations/invoices/orders keep `event_id = NULL`.
- Existing invoices get `event_fee = 0`.
- Existing game services and products remain unchanged.

### 8.4 Deployment sequence

1. Deploy backend migration and API.
2. Deploy frontend navigation and pages.
3. Run backup registry coverage and migration tests.
4. Create default packages/add-ons through the admin UI (no hard-coded seed data).
5. Enable `events_enabled` setting.
6. Pilot with staff on a small number of events.

---

## 9. Testing Strategy

### 9.1 Backend unit tests

- Event status transitions and invalid transition rejection.
- Pricing calculation: package base, per-person, add-ons, manual adjustment, deposit percentage, tax, discount.
- Billable guest selection for quote vs completion.
- Cancellation policy and refundable amount.
- Event code generation uniqueness.
- Tournament bracket generation:
  - single elimination with byes,
  - round robin pair generation,
  - score update and winner advancement,
  - standings calculation.

### 9.2 Backend integration tests

- Create event with multiple tables; confirm creates linked reservations; cancel releases them.
- Overlapping table reservation blocks event confirmation.
- Overlapping boardgame reservation/active session blocks boardgame allocation.
- Event invoice generation creates `invoice_items.item_type = 'event'` and `invoices.event_fee`.
- Deposit payment updates invoice and event payment status; overpayment is rejected.
- Refund updates event/invoice status and writes audit log.
- Normal Café Mode allows birthday/family events and blocks tournament/boardgame allocation.
- Backup export/import includes all event tables and preserves relationships.
- Backup registry coverage test passes.

### 9.3 Migration tests

- Upgrade from revision `021` to `022` on SQLite and PostgreSQL.
- Downgrade back to `021` and re-upgrade.
- Verify idempotent re-run does not fail when tables/columns already exist.

### 9.4 API and permission tests

- Admin, manager, staff, and salon role matrix.
- Salon cannot edit charges, confirm, cancel, record payments, or manage tournament setup.
- Staff can check in guests and update match scores but cannot refund.
- Unauthenticated requests return `401`.

### 9.5 Frontend validation

- `npm run build` in `frontend/`.
- TypeScript type checks for new event/tournament types.
- Manual RTL/mobile checks for wizard, detail tabs, calendar, and bracket.
- Verify Jalali date/time display and Tehran timezone behavior.

### 9.6 Performance checks

- Event list uses pagination and summary projection; no N+1 for allocations.
- Event detail eager-loads allocations, participants, charges, tasks, and tournament data in a bounded number of queries.
- Calendar query uses `(status, start_time)` index.
- Availability check batches table conflicts instead of querying one table at a time.

---

## 10. Rollout Plan

### 10.1 Delivery phases

| Phase | Scope | Estimate |
|---|---|---:|
| 0. Product decisions | Confirm billing modes, deposit rules, cancellation policy, tournament formats, role matrix | 2–3 days |
| 1. Core backend | Models, migration, core event API, reservations integration, availability | 5–7 days |
| 2. Billing and reporting | Event invoice, partial payments, refunds, reports, dashboard, backup registry | 5–7 days |
| 3. Frontend core | Navigation, list, wizard, detail tabs, participants, tables, tasks | 8–10 days |
| 4. Tournament | Config, teams, bracket generation, match scoring, standings, UI | 5–7 days |
| 5. QA and rollout | API/UI tests, UAT, migration rehearsal, staff training, pilot | 4–5 days |

**Total:** approximately 29–39 person-days. With one full-stack developer, plan for 6–8 weeks including buffer. With two developers (backend + frontend) and part-time QA, plan for 4–5 weeks.

### 10.2 Milestones

- **M1 — Data foundation:** migration and models merged; backup registry green.
- **M2 — Booking workflow:** create/quote/confirm/cancel event with multi-table reservations.
- **M3 — Commercial workflow:** packages, charges, invoice, deposit, balance, refund.
- **M4 — Operations:** guest list, check-in, tasks, calendar, table badges.
- **M5 — Tournament:** teams, bracket, scores, standings.
- **M6 — Pilot:** 5–10 real events, feedback, fixes, full rollout.

### 10.3 KPIs to measure after rollout

- Quote-to-confirmation conversion rate.
- Deposit collection rate and average days to deposit.
- Cancellation and no-show rate.
- Average event revenue and average guests per event.
- Event table utilization during reserved hours.
- Percentage of events settled on the event day.
- Tournament completion rate and average participants.

---

## 11. Technical Suggestions

1. **Keep it a modular monolith.** The application is a single-tenant ERP with one database and one deployment. A separate events service would add operational cost without solving a current constraint.
2. **Use one Event aggregate, not one table per occasion.** Event types differ mainly in configuration and optional tournament data. Separate tables would duplicate guest, table, billing, and task logic.
3. **Mirror table allocations into reservations.** This is the highest-leverage integration: existing conflict checks, reservation calendar, table visual, and staff habits keep working.
4. **Snapshot commercial terms.** Store package name, base price, per-person price, add-on prices, deposit, and cancellation policy on the event/charges. Catalog edits must not rewrite history.
5. **Make event revenue explicit.** Add `invoices.event_fee` and `invoice_items.item_type = 'event'`. Never disguise event packages as `game_service` or `product`.
6. **Use a separate partial-payment path for deposits.** Existing settlement logic assumes full payment. Add a small, audited `record_event_payment()` service instead of weakening existing settlement validation.
7. **Use `billing_mode` to prevent double charging.** Package events should not also create per-person game sessions.
8. **Use transactions and deterministic locks.** Lock the event row and requested tables in ascending table-ID order before conflict checks and confirmation. This reduces race conditions and deadlocks on PostgreSQL.
9. **Add database constraints and indexes.** Unique `(event_id, table_id)`, unique `(tournament_id, round_number, match_number)`, unique `event_code`, and indexes on status/time/type.
10. **Use `Literal` status types and service transitions.** Do not let PATCH update `status` directly. Explicit actions make audit logs and business rules reliable.
11. **Use a feature flag.** Add `events_enabled` to `app_settings` so the module can be enabled after migration and staff training without redeploying.
12. **Keep the UI lightweight.** Use existing React/Tailwind components, CSS brackets, and `useVisibilityPolling`. Avoid adding a heavy calendar or bracket dependency for the first release.
13. **Add idempotency to payment and confirmation actions.** Accept an `Idempotency-Key` header or request key; reject duplicate payment submissions before creating a second `payments` row.
14. **Use existing audit and backup infrastructure.** Every new table must be in the backup registry and every consequential action must be audited.
15. **Do not block the whole events module in Normal Café Mode.** Events are valuable to a normal café too. Block only boardgame/tournament-specific operations.

---

## 12. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---:|---:|---|
| Double-booking during concurrent confirmations | Medium | High | Transactional row locks, deterministic table lock order, re-check at confirm, integration tests |
| Event billing conflicts with existing invoice logic | Medium | High | Additive `event_fee`/`item_type = 'event'`, update all invoice consumers, regression tests |
| Normal Café Mode regressions | Medium | Medium | Feature-level checks, do not block `/events`, explicit tests for allowed/blocked operations |
| Scope creep into online booking, SMS, advanced brackets | High | Medium | Phase gates, non-goals section, explicit MVP formats |
| Backup/restore misses new tables | Medium | High | Add to `MODELS_IN_ORDER`, keep `verify_registry_coverage()` test green |
| UI complexity slows staff adoption | Medium | Medium | Four-step wizard, sensible defaults, Persian labels, pilot with staff |
| Money rounding errors | Low | High | Round to integer Toman at payment boundaries, snapshot prices, test totals |
| Timezone confusion | Low | High | Reuse Tehran naive helpers and Jalali components; test near midnight |
| Permission leakage for salon/staff roles | Medium | Medium | Server-side role dependencies, permission matrix tests |

---

## 13. Acceptance Criteria

- [ ] A staff member can create an event with type, organizer, time, expected guests, package, tables, and add-ons.
- [ ] The system blocks overlapping table, boardgame, and active-session conflicts at confirmation.
- [ ] Confirming an event creates linked reservations and an event invoice; cancelling releases them.
- [ ] Package and add-on prices are snapshotted and historical events are not changed by catalog edits.
- [ ] A deposit payment can be recorded, and the event shows deposit paid, balance, and payment status.
- [ ] Event invoices use `event_fee` and `item_type = 'event'` and appear correctly in invoice views and prints.
- [ ] Guest list, RSVP, check-in, group labels, and event tasks work on desktop and mobile.
- [ ] Tournament events support teams, single-elimination and round-robin generation, score entry, and standings.
- [ ] Normal Café Mode allows family reunions, birthdays, and parties while blocking tournament/boardgame operations.
- [ ] Admin, manager, staff, and salon permissions match the permission matrix.
- [ ] Every consequential action writes an audit log entry.
- [ ] Backup export/restore includes all event tables and passes registry coverage.
- [ ] Alembic upgrade/downgrade and local bootstrap both work on SQLite and PostgreSQL.
- [ ] Event reports show revenue, deposits, balances, cancellations, and utilization.
- [ ] The frontend builds and passes manual RTL, Jalali, and mobile checks.

---

## 14. Decisions Requested

The following defaults are recommended for the first release:

1. **Event types:** fixed set (`family_reunion`, `birthday`, `party`, `tournament`, `other`); configurable types later.
2. **Billing modes:** support `package` and `session`; defer `hybrid`.
3. **Tournament formats:** support single elimination and round robin; defer double elimination and Swiss.
4. **Deposits:** partial payments against one event invoice; refunds recorded in `event_refunds`.
5. **Normal Café Mode:** allow non-boardgame events; block tournament and boardgame allocation.
6. **Venue buyout:** admin/manager only; requires all active tables to be conflict-free.
7. **Recurring events:** defer to phase 2.
8. **Notifications:** dashboard alerts for deposits/upcoming events in MVP; SMS/WhatsApp later.

If these defaults are approved, implementation can start with Phase 0 and the migration/model work.
