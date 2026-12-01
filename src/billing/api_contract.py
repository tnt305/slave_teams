"""Callable interface for an injected KAN-4 invoice pricing function."""

from __future__ import annotations

from typing import Protocol

from billing.calculator import InvoicePricing
from billing.models import Invoice


class BillingCore(Protocol):
    def __call__(self, invoice: Invoice, *, coupon_code: str | None) -> InvoicePricing:
        """Return computed amounts or raise CouponError for business failures."""
        ...
