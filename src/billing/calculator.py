from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from typing import Optional

from billing.coupons import (
    Clock,
    CouponError,
    CouponErrorCode,
    CouponKind,
    CouponLookup,
)
from billing.models import Invoice, LineItem


def calculate_subtotal(items: list[LineItem]) -> float:
    """Return the sum of quantity * unit_price for all line items."""
    return round(sum(item.quantity * item.unit_price for item in items), 2)


def apply_discount(amount: float, discount_percent: float) -> float:
    """Apply a percentage discount (0-100) to an amount."""
    if not 0.0 <= discount_percent <= 100.0:
        raise ValueError("discount_percent must be between 0 and 100")
    return round(amount * (1.0 - discount_percent / 100.0), 2)


@dataclass(frozen=True)
class InvoicePricing:
    total: float
    coupon_discount: float


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def calculate_invoice_pricing(
    invoice: Invoice,
    *,
    coupon_code: Optional[str] = None,  # noqa: UP045
    lookup_coupon: Optional[CouponLookup] = None,  # noqa: UP045
    clock: Clock = _utc_now,
) -> InvoicePricing:
    """Price an invoice without mutating it, applying at most one coupon before tax."""
    if coupon_code is not None and not isfinite(invoice.tax_rate):
        raise ValueError("tax_rate must be finite when applying a coupon")
    if invoice.tax_rate < 0:
        raise ValueError("tax_rate must be non-negative")
    subtotal = calculate_subtotal(invoice.items)
    if coupon_code is not None and not isfinite(subtotal):
        raise ValueError("subtotal must be finite when applying a coupon")
    eligible = apply_discount(subtotal, invoice.discount_percent)
    taxable = eligible

    if coupon_code is not None:
        if lookup_coupon is None:
            raise ValueError("lookup_coupon is required when a coupon code is supplied")
        coupon = lookup_coupon(coupon_code)
        if coupon is None:
            raise CouponError(CouponErrorCode.NOT_FOUND)
        # Compare absolute instants, including across daylight saving transitions.
        now = clock()
        if now.utcoffset() is None:
            raise ValueError("coupon clock must return a timezone-aware datetime")
        if now.astimezone(timezone.utc) >= coupon.expires_at.astimezone(timezone.utc):
            raise CouponError(CouponErrorCode.EXPIRED)
        if eligible < coupon.minimum_eligible_amount:
            raise CouponError(CouponErrorCode.INELIGIBLE)

        if coupon.kind is CouponKind.PERCENT:
            taxable = apply_discount(eligible, coupon.value)
        else:
            discount = min(eligible, round(coupon.value, 2))
            taxable = round(eligible - discount, 2)

    total = round(taxable * (1.0 + invoice.tax_rate), 2)
    if coupon_code is not None and not isfinite(total):
        raise ValueError("total must be finite when applying a coupon")
    return InvoicePricing(
        total=total,
        coupon_discount=round(eligible - taxable, 2) if coupon_code is not None else 0.0,
    )


def calculate_invoice_total(invoice: Invoice) -> float:
    """Compute final invoice total after discount and tax."""
    return calculate_invoice_pricing(invoice).total
