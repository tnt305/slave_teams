"""Core interface used by the billing API pending the KAN-4 integration."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from billing.models import Invoice


@dataclass(frozen=True)
class InvoiceAmounts:
    total: float
    discount_amount: float = 0.0


class CouponFailure(str, Enum):
    NOT_FOUND = "coupon_not_found"
    EXPIRED = "coupon_expired"
    INELIGIBLE = "coupon_ineligible"


class CouponRejected(Exception):
    def __init__(self, reason: CouponFailure) -> None:
        self.reason = reason
        super().__init__(reason.value)


class BillingCore(Protocol):
    def __call__(self, invoice: Invoice, *, coupon_code: str | None) -> InvoiceAmounts:
        """Return computed amounts or raise CouponRejected for business failures."""
        ...
