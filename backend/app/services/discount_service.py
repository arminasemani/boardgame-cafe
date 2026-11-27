"""
Settlement Discount Calculation Service.

Supports unambiguous targeted discounts at settlement:
- Targets:
  - 'boardgame' (هزینه بردگیم)
  - 'cafe' (هزینه کافه)
  - 'invoice' (کل فاکتور)
- Types:
  - 'fixed' (مبلغ ثابت به تومان)
  - 'percent' (درصدی ٪)

Rules:
1. Club membership discount continues to apply to members' boardgame fees.
2. Percentage discount applies ONLY to the selected target subtotal.
3. Fixed discount cannot be negative and cannot exceed its selected target subtotal.
4. Legacy callers passing only `custom_discount_amount` are treated as
   `target='invoice', discount_type='fixed', discount_value=custom_discount_amount`.
"""
import json
from typing import Any, Dict, Optional

VALID_DISCOUNT_TARGETS = ("boardgame", "cafe", "invoice")
VALID_DISCOUNT_TYPES = ("fixed", "percent")

DISCOUNT_TARGET_LABELS_FA: Dict[str, str] = {
    "boardgame": "هزینه بردگیم",
    "cafe": "هزینه کافه",
    "invoice": "کل فاکتور",
}

DISCOUNT_TYPE_LABELS_FA: Dict[str, str] = {
    "fixed": "مبلغ ثابت",
    "percent": "درصدی",
}


def calculate_settlement_discount(
    *,
    boardgame_fee: float,
    cafe_fee: float,
    membership_discount: float = 0.0,
    discount_target: Optional[str] = None,
    discount_type: Optional[str] = None,
    discount_value: Optional[float] = None,
    legacy_custom_discount_amount: Optional[float] = None,
) -> Dict[str, Any]:
    bg_fee = max(0.0, float(boardgame_fee or 0.0))
    cf_fee = max(0.0, float(cafe_fee or 0.0))
    subtotal = bg_fee + cf_fee
    mem_disc = min(max(0.0, float(membership_discount or 0.0)), bg_fee)

    # Resolve target & type with full backward compatibility
    target = (discount_target or "invoice").strip().lower()
    if target not in VALID_DISCOUNT_TARGETS:
        raise ValueError("هدف تخفیف نامعتبر است (باید یکی از boardgame، cafe یا invoice باشد)")

    d_type = (discount_type or "fixed").strip().lower()
    if d_type not in VALID_DISCOUNT_TYPES:
        raise ValueError("نوع تخفیف نامعتبر است (باید fixed یا percent باشد)")

    # Determine effective raw discount value
    if discount_value is not None:
        raw_val = float(discount_value)
    elif legacy_custom_discount_amount is not None:
        raw_val = float(legacy_custom_discount_amount)
        d_type = "fixed"
    else:
        raw_val = 0.0

    if raw_val < 0:
        raise ValueError("مقدار تخفیف نمی‌تواند منفی باشد")
    if d_type == "percent" and raw_val > 100.0:
        raise ValueError("درصد تخفیف نمی‌تواند بیشتر از ۱۰۰ درصد باشد")

    # Target subtotal after membership discount on boardgame
    bg_after_mem = max(0.0, bg_fee - mem_disc)
    if target == "boardgame":
        target_base = bg_after_mem
    elif target == "cafe":
        target_base = cf_fee
    else:
        target_base = max(0.0, subtotal - mem_disc)

    if raw_val == 0.0 or target_base <= 0.0:
        custom_applied = 0.0
    elif d_type == "percent":
        custom_applied = round((target_base * raw_val) / 100.0, 2)
        custom_applied = min(custom_applied, target_base)
    else:
        custom_applied = min(raw_val, target_base)

    total_discount = round(min(subtotal, mem_disc + custom_applied), 2)
    taxable_base = round(max(0.0, subtotal - total_discount), 2)

    target_label = DISCOUNT_TARGET_LABELS_FA[target]
    type_label = DISCOUNT_TYPE_LABELS_FA[d_type]

    if custom_applied > 0:
        if d_type == "percent":
            val_display = f"{int(raw_val) if float(raw_val).is_integer() else raw_val}٪"
            summary_fa = f"تخفیف {val_display} روی {target_label}"
        else:
            summary_fa = f"تخفیف مبلغ ثابت روی {target_label}"
    else:
        summary_fa = ""

    breakdown = {
        "membership_discount_amount": round(mem_disc, 2),
        "custom_discount_amount": round(custom_applied, 2),
        "discount_target": target,
        "discount_target_label_fa": target_label,
        "discount_type": d_type,
        "discount_type_label_fa": type_label,
        "discount_value": raw_val,
        "target_base_amount": round(target_base, 2),
        "total_discount": total_discount,
        "taxable_base": taxable_base,
        "summary_fa": summary_fa,
    }
    breakdown["breakdown_json"] = json.dumps(breakdown, ensure_ascii=False)
    return breakdown
