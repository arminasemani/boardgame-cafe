#!/usr/bin/env python3
"""Static verification for the BUG_HUNT_REPORT_2026-12-13 remediation.

Two independent modes:

* default            -> assert every in-scope fix is actually present in the
                        source tree (prints ``bugfix source verification passed``).
* ``--report``       -> assert ``docs/BUG_HUNT_REPORT_2026-12-13.md`` carries the
                        upgraded remediation status section (prints
                        ``bugfix report verification passed``).

Every finding in the report is checked, including the time/UTC cluster
(H3, H4, H5, M10) fixed on 2026-12-16. The ``--report`` mode asserts the
upgraded status section marks all 26 findings FIXED and records no finding as
out of scope.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
from dataclasses import dataclass, field
from typing import Callable, List, Optional

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = REPO_ROOT / "docs" / "BUG_HUNT_REPORT_2026-12-13.md"

# Findings fixed by this remediation (see the report for details).
FIXED_IDS = [
    "C1", "C2",
    "H1", "H2", "H3", "H4", "H5",
    "M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10",
    "L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9",
]


@dataclass
class Check:
    id: str
    desc: str
    path: str
    contains: List[str] = field(default_factory=list)
    not_contains: List[str] = field(default_factory=list)
    custom: Optional[Callable[[str], Optional[str]]] = None


def _settings_out_body(text: str) -> str:
    m = re.search(r"class SettingsOut\b", text)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"\nclass \w+", rest)
    return rest[: nxt.start()] if nxt else rest


def _check_sidebar_backup_is_super(text: str) -> Optional[str]:
    """M6: the /backup nav entry must live inside the isSuper conditional."""
    for line in text.splitlines():
        if "'/backup'" in line and "💾" in line:
            indent = len(line) - len(line.lstrip())
            if indent < 10:
                return "backup nav entry is not nested inside the isSuper array"
            return None
    return "backup nav entry not found"


CHECKS: List[Check] = [
    # ---- Critical -----------------------------------------------------------
    Check("C1", "dev default disables licence enforcement",
          "local.sh",
          contains=['LICENSE_ENFORCEMENT_ENABLED="${LICENSE_ENFORCEMENT_ENABLED:-false}"']),
    Check("C1", ".env.example documents the dev licence default",
          ".env.example",
          contains=["LICENSE_ENFORCEMENT_ENABLED=false"]),
    Check("C2", "config exposes the known insecure default key",
          "backend/app/core/config.py",
          contains=["DEFAULT_INSECURE_SECRET_KEY", "def validate_production_settings"],
          custom=lambda t: None if "Refusing to start with the publicly known default key" in t
          else "production validation message missing"),
    Check("C2", "render.yaml injects ENV/SECRET_KEY without a committed value",
          "render.yaml",
          contains=["key: ENV", "value: production", "key: SECRET_KEY", "sync: false"]),
    # ---- High ---------------------------------------------------------------
    Check("H1", "google-sheets webhook requires staff auth",
          "backend/app/api/v1/boardgames.py",
          contains=["def google_sheets_on_edit_webhook",
                    "current_user: User = Depends(require_staff_or_above)"]),
    Check("H2", "void/delete share the guarded session-effects helper",
          "backend/app/api/v1/invoices.py",
          contains=["def _apply_invoice_cancellation_session_effects"]),
    Check("H3", "dashboard today window starts at Tehran midnight",
          "backend/app/services/dashboard_service.py",
          contains=["tehran_day_start_utc_naive", "tehran_date_of"],
          not_contains=["today_start = now.replace"]),
    Check("H4", "a Tehran local formatter exists alongside the UTC formatter",
          "backend/app/core/jalali.py",
          contains=["TEHRAN_OFFSET", "def format_datetime_shamsi_local",
                    "def format_date_shamsi_local"]),
    Check("H4", "printed receipts/kitchen tickets render Tehran wall-clock time",
          "backend/app/services/kitchen_printer_service.py",
          contains=["format_datetime_shamsi_local(datetime.datetime.utcnow())"]),
    Check("H4", "receipt renderer converts UTC to Tehran before formatting",
          "backend/app/services/receipt_renderer.py",
          contains=["TEHRAN_OFFSET"]),
    Check("H4", "kitchen ticket jalali fields use the local formatter",
          "backend/app/api/v1/kitchen_tickets.py",
          contains=["format_datetime_shamsi_local"]),
    Check("H4", "Excel exports use Tehran dates/times",
          "backend/app/services/excel_export_service.py",
          contains=["format_date_shamsi_local", "to_tehran_naive"]),
    Check("H4", "audit export uses the local formatter",
          "backend/app/api/v1/audit.py",
          contains=["format_datetime_shamsi_local"]),
    Check("H4", "inventory transaction jalali fields use the local formatter",
          "backend/app/api/v1/inventory.py",
          contains=["format_datetime_shamsi_local", "to_tehran_naive"]),
    Check("H5", "report date filters and buckets use Tehran day boundaries",
          "backend/app/api/v1/reports.py",
          contains=["tehran_day_bounds_utc_naive", "tehran_month_bounds_utc_naive",
                    "_tehran_start_utc", "_tehran_end_utc"],
          not_contains=["datetime.combine("]),
    # ---- Medium -------------------------------------------------------------
    Check("M1", "CORS no longer reflects arbitrary origins",
          "backend/app/main.py",
          contains=["allow_origins=settings.BACKEND_CORS_ORIGINS"],
          not_contains=["allow_origin_regex"]),
    Check("M2", "/auth/login applies the shared login limiter",
          "backend/app/api/v1/auth.py",
          contains=["from app.core.rate_limit import", "check_login_rate_limit(rate_key)",
                    "record_failed_login(rate_key)"]),
    Check("M3", "shared limiter resolves the forwarded client IP",
          "backend/app/core/rate_limit.py",
          contains=["def client_ip_from_request", "x-forwarded-for", "def login_rate_limit_key"]),
    Check("M3", "POS login uses the shared keyed limiter",
          "backend/app/api/v1/pos_html.py",
          contains=["from app.core.rate_limit import", "rate_key = login_rate_limit_key(request"]),
    Check("M4", "401 handling distinguishes login/unauthenticated calls",
          "frontend/src/lib/api.ts",
          contains=["const isLoginRequest = endpoint.startsWith('/auth/login')", "requiresAuth &&"]),
    Check("M5", "customers.list forwards limit/skip/is_club_member",
          "frontend/src/lib/api.ts",
          contains=["q.append('limit', String(params.limit))",
                    "q.append('skip', String(params.skip))",
                    "q.append('is_club_member', String(params.is_club_member))"]),
    Check("M6", "/backup nav entry is super-admin only",
          "frontend/src/components/Sidebar.tsx",
          custom=_check_sidebar_backup_is_super),
    Check("M7", "non-boardgame table checkout records tax fields",
          "backend/app/api/v1/tables.py",
          contains=["tax_enabled=apply_tax", "taxable_base=taxable_base"]),
    Check("M7", "non-boardgame order payment records tax fields",
          "backend/app/api/v1/orders.py",
          contains=["tax_enabled=apply_tax", "taxable_base=unpaid_total"]),
    Check("M8", "frontend builds fail on type/lint errors again",
          "frontend/next.config.js",
          not_contains=["ignoreBuildErrors", "ignoreDuringBuilds"]),
    Check("M9", "backend reads the repository-root .env",
          "backend/app/core/config.py",
          contains=["_REPO_ROOT", "env_file=(", "str(_REPO_ROOT / \".env\")"]),
    Check("M10", "shared UTC/Tehran time helpers module exists",
          "backend/app/core/time_utils.py",
          contains=["def now_utc_naive", "def to_utc_naive",
                    "def tehran_local_to_utc_naive", "def tehran_date_of"]),
    Check("M10", "reservation writes convert Tehran input to UTC-naive",
          "backend/app/api/v1/reservations.py",
          contains=["tehran_local_to_utc_naive", "created_at=now_utc_naive()"]),
    Check("M10", "reservation conflict checks compare in UTC",
          "backend/app/services/reservation_service.py",
          contains=["to_utc_naive", "now_utc_naive"]),
    Check("M10", "reservation API payloads serialize UTC with a Z suffix",
          "backend/app/api/v1/tables.py",
          contains=['"start_time": res.start_time.isoformat() + "Z"',
                    '"end_time": res.end_time.isoformat() + "Z"']),
    Check("M10", "reservation response schema serializes UTC with a Z suffix",
          "backend/app/schemas/reservation.py",
          contains=["field_serializer", 'dt.isoformat() + "Z"']),
    Check("M10", "a migration shifts existing reservation rows to UTC",
          "backend/alembic/versions/024_reservations_utc.py",
          contains=['revision = "024_reservations_utc"', "def upgrade", "def downgrade"]),
    # ---- Low ----------------------------------------------------------------
    Check("L1", "invoice money columns use exact NUMERIC(14,2)",
          "backend/app/models/invoice.py",
          contains=["MONEY = Numeric(14, 2, asdecimal=False)", "subtotal = Column(MONEY",
                    "final_amount = Column(MONEY", "taxable_base = Column(MONEY"]),
    Check("L1", "a NUMERIC migration ships for existing databases",
          "backend/alembic/versions/022_money_numeric.py",
          contains=["Numeric(14, 2)", "def upgrade"]),
    Check("L2", "frontend image builds on Node 20",
          "frontend/Dockerfile",
          contains=["FROM node:20-alpine"],
          not_contains=["node:18"]),
    Check("L3", "discount edits recompute tax instead of dropping it",
          "backend/app/api/v1/checkouts.py",
          contains=["inv.taxable_base = taxable_base",
                    "inv.tax_amount = round(taxable_base",
                    "inv.final_amount = taxable_base + inv.tax_amount"]),
    Check("L4", "one canonical points-award rate is shared",
          "backend/app/core/config.py",
          contains=["DEFAULT_POINTS_AWARD_RATE = 1.0"]),
    Check("L4", "init_db seeds the canonical points rate",
          "backend/init_db.py",
          contains=["from app.core.config import DEFAULT_POINTS_AWARD_RATE",
                    "str(DEFAULT_POINTS_AWARD_RATE)"]),
    Check("L4", "billing service falls back to the canonical rate",
          "backend/app/services/billing_service.py",
          contains=["DEFAULT_POINTS_AWARD_RATE"]),
    Check("L5", "SettingsOut no longer leaks Google Sheets details",
          "backend/app/schemas/setting.py",
          custom=lambda t: None if "google_sheets_url" not in _settings_out_body(t)
          else "SettingsOut still exposes google_sheets_url"),
    Check("L6", "sheets worker single-flights on PostgreSQL",
          "backend/app/services/google_sheets_service.py",
          contains=["pg_try_advisory_lock", "def _try_acquire_sync_lock"]),
    Check("L7", "table start takes a row lock",
          "backend/app/services/session_service.py",
          contains=["with_for_update()"]),
    Check("L8", "cached GETs cannot repopulate the cache after a mutation",
          "frontend/src/lib/api.ts",
          contains=["let cacheGeneration = 0", "requestGeneration === cacheGeneration"]),
    Check("L9", "Render guides no longer claim automatic SQLite fallback",
          "RENDER_GUIDE.md",
          contains=["ALLOW_SQLITE_FALLBACK=true"],
          not_contains=["سیستم به دیتابیس محلی SQLite سوئیچ کرده"]),
    Check("L9", "Render deployment guide corrected",
          "RENDER_DEPLOYMENT_GUIDE.md",
          contains=["ALLOW_SQLITE_FALLBACK=true"],
          not_contains=["سیستم به SQLite محلی سوئیچ می‌کند"]),
]


def run_source_checks() -> int:
    failures: List[str] = []
    for chk in CHECKS:
        target = REPO_ROOT / chk.path
        if not target.exists():
            failures.append(f"[{chk.id}] {chk.desc}: missing file {chk.path}")
            continue
        text = target.read_text(encoding="utf-8")
        for needle in chk.contains:
            if needle not in text:
                failures.append(f"[{chk.id}] {chk.desc}: {chk.path} missing {needle!r}")
        for needle in chk.not_contains:
            if needle in text:
                failures.append(f"[{chk.id}] {chk.desc}: {chk.path} still contains {needle!r}")
        if chk.custom is not None:
            problem = chk.custom(text)
            if problem:
                failures.append(f"[{chk.id}] {chk.desc}: {problem}")

    if failures:
        print("bugfix source verification FAILED")
        for line in failures:
            print("  - " + line)
        return 1
    print(f"checking {len(CHECKS)} source invariants across {len(FIXED_IDS)} findings...")
    print("bugfix source verification passed")
    return 0


STATUS_HEADER = "## 10. Remediation Status (2026-12-16)"


def run_report_checks() -> int:
    if not DOC.exists():
        print(f"bugfix report verification FAILED: {DOC} missing")
        return 1
    text = DOC.read_text(encoding="utf-8")
    failures: List[str] = []

    if STATUS_HEADER not in text:
        failures.append(f"missing section header {STATUS_HEADER!r}")
    if "Awaiting approval to implement" in text:
        failures.append("stale 'awaiting approval' footer still present")
    if "2026-12-16" not in text:
        failures.append("remediation date 2026-12-16 not recorded")
    if "⛔ OUT OF SCOPE" in text:
        failures.append("stale '⛔ OUT OF SCOPE' marker still present")

    rows: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"\|\s*([A-Z]\d+)\s*\|(.+)\|\s*$", line)
        if m and m.group(1) not in rows:
            rows[m.group(1)] = m.group(2)

    for fid in FIXED_IDS:
        row = rows.get(fid)
        if row is None:
            failures.append(f"status table has no row for {fid}")
        elif "FIXED" not in row:
            failures.append(f"status row for {fid} is not marked FIXED")
        elif "OUT OF SCOPE" in row.upper():
            failures.append(f"status row for {fid} still marked OUT OF SCOPE")

    if failures:
        print("bugfix report verification FAILED")
        for line in failures:
            print("  - " + line)
        return 1
    print(f"verified all {len(FIXED_IDS)} findings marked FIXED in the report...")
    print("bugfix report verification passed")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true",
                        help="verify the upgraded report document instead of the source tree")
    args = parser.parse_args(argv)
    return run_report_checks() if args.report else run_source_checks()


if __name__ == "__main__":
    sys.exit(main())
