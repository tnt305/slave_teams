from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from math import isfinite
from typing import Callable, Optional


class CouponKind(Enum):
    FIXED = "fixed"
    PERCENT = "percent"


@dataclass(frozen=True)
class Coupon:
    """An invoice-wide rule supplied by the caller's coupon catalog."""

    kind: CouponKind
    value: float
    expires_at: datetime
    minimum_eligible_amount: float = 0.0

    def __post_init__(self) -> None:
        if self.kind not in (CouponKind.FIXED, CouponKind.PERCENT):
            raise ValueError("unsupported coupon kind")
        if not isfinite(self.value) or self.value < 0:
            raise ValueError("coupon value must be finite and non-negative")
        if self.kind is CouponKind.PERCENT and self.value > 100:
            raise ValueError("coupon percentage must be between 0 and 100")
        if not isfinite(self.minimum_eligible_amount) or self.minimum_eligible_amount < 0:
            raise ValueError("minimum eligible amount must be finite and non-negative")
        if self.expires_at.utcoffset() is None:
            raise ValueError("coupon expiration must be timezone-aware")


CouponLookup = Callable[[str], Optional[Coupon]]
Clock = Callable[[], datetime]


class CouponErrorCode(str, Enum):
    NOT_FOUND = "coupon_not_found"
    EXPIRED = "coupon_expired"
    INELIGIBLE = "coupon_ineligible"


class CouponError(ValueError):
    """A coupon rejection that callers can handle by its stable code."""

    def __init__(self, code: CouponErrorCode) -> None:
        self.code = code
        super().__init__(code.value)
