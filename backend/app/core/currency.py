"""
Currency display-unit helpers (UI / printed output only).

IMPORTANT: The database and every stored/calculated amount is ALWAYS in Toman.
These helpers only convert Toman values into the configured display unit
(Toman or Rial) for presentation, and convert user-entered display amounts back
to Toman before they are persisted. Conversion rate: 1 Toman = 10 Rial.
"""

from typing import Any

RIAL_PER_TOMAN = 10
TOMAN_LABEL = "تومان"
RIAL_LABEL = "ریال"


def normalize_currency_mode(value: Any) -> str:
    """Returns 'rial' or 'toman' (default)."""
    return "rial" if str(value or "").strip().lower() == "rial" else "toman"


def currency_label(mode: Any = "toman") -> str:
    return RIAL_LABEL if normalize_currency_mode(mode) == "rial" else TOMAN_LABEL


def to_display(toman_amount: Any, mode: Any = "toman") -> float:
    """Converts a base (Toman) amount into the active display currency."""
    try:
        n = float(toman_amount or 0.0)
    except (TypeError, ValueError):
        n = 0.0
    return n * RIAL_PER_TOMAN if normalize_currency_mode(mode) == "rial" else n


def to_base(display_amount: Any, mode: Any = "toman") -> float:
    """Converts an amount entered in the active display currency back to Toman."""
    try:
        n = float(display_amount or 0.0)
    except (TypeError, ValueError):
        n = 0.0
    return n / RIAL_PER_TOMAN if normalize_currency_mode(mode) == "rial" else n
