"""Pure money calculation rules: exact integer paise GST splits and pro-rated refund caps."""
from __future__ import annotations

GST_RATE_PERCENT = 18
DEFAULT_INSTRUCTOR_RATE_PAISE = 25000


def split_gst_inclusive(total_paise: int, gst_percent: int = GST_RATE_PERCENT) -> tuple[int, int, int, int]:
    """Split a GST-inclusive line total into (base_paise, gst_paise, cgst_paise, sgst_paise).

    Guarantees base_paise + cgst_paise + sgst_paise == total_paise exactly in integer paise.
    """
    if total_paise < 0:
        raise ValueError("total_paise must be non-negative")
    if gst_percent == 0 or total_paise == 0:
        return total_paise, 0, 0, 0
    # Nearest-paisa base: round(total * 100 / (100 + gst_percent))
    denom = 100 + gst_percent
    base_paise = (total_paise * 100 + denom // 2) // denom
    gst_paise = total_paise - base_paise
    cgst_paise = gst_paise // 2
    sgst_paise = gst_paise - cgst_paise
    assert base_paise + cgst_paise + sgst_paise == total_paise
    return base_paise, gst_paise, cgst_paise, sgst_paise


def prorate_refund_cap(package_price_paise: int, lessons_included: int | None, lessons_consumed: int) -> int:
    """Maximum refundable amount for a package, pro-rated by unconsumed lessons."""
    if lessons_included is None or lessons_included <= 0:
        return 0
    unconsumed = max(0, lessons_included - max(0, lessons_consumed))
    return (package_price_paise * unconsumed) // lessons_included
