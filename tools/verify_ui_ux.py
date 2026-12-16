#!/usr/bin/env python3
"""Static verification for the first UI/UX remediation slice."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_SRC = ROOT / "frontend" / "src"
FRONTEND_APP = FRONTEND_SRC / "app"
FRONTEND_COMPONENTS = FRONTEND_SRC / "components"
UI_DIR = FRONTEND_COMPONENTS / "ui"
LEDGER = ROOT / ".unlazy" / "ui-ux" / "GATES.md"
POS_HTML = ROOT / "backend" / "app" / "api" / "v1" / "pos_html.py"


def read(path: Path) -> str:
    if not path.exists():
        raise AssertionError(f"missing file: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def require(path: Path, *needles: str) -> None:
    text = read(path)
    missing = [needle for needle in needles if needle not in text]
    if missing:
        rel = path.relative_to(ROOT)
        raise AssertionError(f"{rel} is missing: {', '.join(missing)}")


def check_lint() -> None:
    text = read(LEDGER)
    if not text.startswith("# Gates:"):
        raise AssertionError("ledger must start with '# Gates:'")
    if "OWNS:" not in text:
        raise AssertionError("ledger must declare OWNS:")
    gate_lines = re.findall(r"^- \[[ x]\] (G\d+): .+$", text, re.MULTILINE)
    if not gate_lines:
        raise AssertionError("ledger has no gates")
    if len(gate_lines) != len(set(gate_lines)):
        raise AssertionError("ledger has duplicate gate ids")
    if text.count("CHECK:") != text.count("EXPECT:"):
        raise AssertionError("every runnable gate must have CHECK and EXPECT")
    print("UI_UX_LEDGER_OK")


def check_primitives() -> None:
    require(
        UI_DIR / "Modal.tsx",
        "createPortal",
        "role={role}",
        "'dialog'",
        "aria-modal",
        "Escape",
        "document.body.style.overflow",
        "Tab",
        "aria-labelledby",
    )
    require(
        UI_DIR / "ConfirmDialog.tsx",
        "confirmAction",
        "ConfirmDialogHost",
        'role="alertdialog"',
        "requireText",
        "useConfirmDialog",
    )
    require(UI_DIR / "IconButton.tsx", "aria-label", "label:")
    require(
        UI_DIR / "FormField.tsx",
        "htmlFor",
        "aria-invalid",
        "aria-describedby",
        "useId",
    )
    require(UI_DIR / "AsyncState.tsx", "ErrorState", "EmptyState", "LoadingState")
    require(UI_DIR / "index.ts", "Modal", "confirmAction", "IconButton", "FormField")
    print("UI_UX_PRIMITIVES_OK")


def check_no_native_confirm() -> None:
    pattern = re.compile(r"(?<![A-Za-z0-9_])confirm\s*\(")
    offenders: list[str] = []
    for base in (FRONTEND_APP, FRONTEND_COMPONENTS):
        for path in sorted(base.rglob("*")):
            if path.suffix not in {".ts", ".tsx"}:
                continue
            text = path.read_text(encoding="utf-8")
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                offenders.append(f"{path.relative_to(ROOT)}:{line}")
    pos_text = read(POS_HTML)
    for match in pattern.finditer(pos_text):
        line = pos_text.count("\n", 0, match.start()) + 1
        offenders.append(f"{POS_HTML.relative_to(ROOT)}:{line}")
    if offenders:
        raise AssertionError("native confirm() remains:\n" + "\n".join(offenders))
    print("UI_UX_NO_NATIVE_CONFIRM_OK")


def check_modal_migration() -> None:
    require(
        FRONTEND_APP / "layout.tsx",
        "ConfirmDialogHost",
        "main-content",
        "پرش به محتوای اصلی",
    )
    core_modals = [
        "StartSessionModal.tsx",
        "CheckoutModal.tsx",
        "TableCafeOrdersModal.tsx",
        "ChangeGameModal.tsx",
        "ResumeGameModal.tsx",
        "TableGameServicesModal.tsx",
        "QrScannerModal.tsx",
    ]
    for name in core_modals:
        path = FRONTEND_COMPONENTS / name
        text = read(path)
        if "from '@/components/ui/Modal'" not in text and 'from "@/components/ui/Modal"' not in text:
            raise AssertionError(f"{path.relative_to(ROOT)} does not import shared Modal")
        if "<Modal" not in text:
            raise AssertionError(f"{path.relative_to(ROOT)} does not render shared Modal")
        if "fixed inset-0 z-50" in text or "fixed inset-0 z-[100]" in text:
            raise AssertionError(f"{path.relative_to(ROOT)} still contains a custom fixed overlay")
    print("UI_UX_MODAL_MIGRATION_OK")


def check_ux_fixes() -> None:
    require(
        FRONTEND_COMPONENTS / "Toast.tsx",
        "'alert'",
        "aria-live",
        "pause",
        "left-4 right-4",
    )
    require(
        FRONTEND_COMPONENTS / "MobileBottomNav.tsx",
        "بیشتر",
        "startsWith",
        "Modal",
    )
    require(
        FRONTEND_COMPONENTS / "Sidebar.tsx",
        "startsWith",
    )
    require(
        FRONTEND_COMPONENTS / "Header.tsx",
        "confirmAction",
        "aria-label",
        "aria-live",
    )
    orders = read(FRONTEND_APP / "orders" / "page.tsx")
    if "setSelectedTableId(tblsData[0].id)" in orders:
        raise AssertionError("orders page still auto-selects the first table")
    if "انتخاب میز" not in orders:
        raise AssertionError("orders page is missing an explicit table-selection placeholder")
    if "w-11 h-11" not in orders and "min-h-11" not in orders:
        raise AssertionError("orders page is missing larger touch targets")
    print("UI_UX_FIXES_OK")


CHECKS = {
    "--lint": check_lint,
    "--primitives": check_primitives,
    "--no-native-confirm": check_no_native_confirm,
    "--modal-migration": check_modal_migration,
    "--ux-fixes": check_ux_fixes,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    for flag in CHECKS:
        parser.add_argument(flag, dest=flag.lstrip("-"), action="store_true")
    args = parser.parse_args()
    selected = [flag for flag in CHECKS if getattr(args, flag.lstrip("-"))]
    if not selected:
        selected = list(CHECKS.keys())
    try:
        for flag in selected:
            CHECKS[flag]()
    except AssertionError as exc:
        print(f"UI_UX_VERIFICATION_FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
