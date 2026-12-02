from copy import deepcopy
from datetime import datetime, timedelta, timezone
from math import isinf, isnan

import pytest

from billing import (
    Coupon,
    CouponError,
    CouponErrorCode,
    CouponKind,
    Invoice,
    InvoicePricing,
    LineItem,
    calculate_invoice_pricing,
    calculate_invoice_total,
)

EXPIRY = datetime(2026, 12, 2, tzinfo=timezone.utc)
ACTIVE_TIME = EXPIRY - timedelta(microseconds=1)


@pytest.fixture
def invoice() -> Invoice:
    return Invoice("INV-COUPON", [LineItem("Plan", 1, 100)], discount_percent=20, tax_rate=0.1)


def test_no_coupon_does_not_use_lookup_or_clock(invoice):
    def unexpected_call(*args):
        pytest.fail("No coupon lookup or clock expected")

    result = calculate_invoice_pricing(invoice, lookup_coupon=unexpected_call, clock=unexpected_call)
    assert result == InvoicePricing(total=88.0, coupon_discount=0.0)
    assert result.total == calculate_invoice_total(invoice)


@pytest.mark.parametrize("code", ["Summer-15", "  Summer-15  ", ""])
def test_supplied_code_is_passed_unchanged_to_configured_lookup(invoice, code):
    seen = []

    def lookup(supplied_code):
        seen.append(supplied_code)
        return Coupon(CouponKind.FIXED, 5, EXPIRY) if supplied_code == code else None

    result = calculate_invoice_pricing(
        invoice, coupon_code=code, lookup_coupon=lookup, clock=lambda: ACTIVE_TIME
    )

    assert seen == [code]
    assert result == InvoicePricing(total=82.50, coupon_discount=5.0)


def test_supplied_code_requires_a_lookup(invoice):
    with pytest.raises(ValueError, match="lookup_coupon is required") as caught:
        calculate_invoice_pricing(invoice, coupon_code="SAVE", clock=lambda: ACTIVE_TIME)

    assert not isinstance(caught.value, CouponError)


@pytest.mark.parametrize(
    "quantity, unit_price, tax_rate, invalid_amount, legacy_check",
    [
        (1, float("nan"), 0.1, "subtotal", isnan),
        (1, float("inf"), 0.1, "subtotal", isinf),
        (2, 1e308, 0.1, "subtotal", isinf),
        (1, 100, float("nan"), "tax_rate", isnan),
        (1, 100, float("inf"), "tax_rate", isinf),
        (1, 1e308, 1.0, "total", isinf),
    ],
    ids=[
        "nan-price", "infinite-price", "subtotal-overflow", "nan-tax", "infinite-tax",
        "total-overflow",
    ],
)
def test_coupon_rejects_non_finite_pricing(
    quantity, unit_price, tax_rate, invalid_amount, legacy_check
):
    invoice = Invoice("INV-NON-FINITE", [LineItem("Plan", quantity, unit_price)], tax_rate=tax_rate)
    catalog = {"SAVE": Coupon(CouponKind.FIXED, 5, EXPIRY)}

    with pytest.raises(ValueError, match=rf"^{invalid_amount} must be finite") as caught:
        calculate_invoice_pricing(
            invoice, coupon_code="SAVE", lookup_coupon=catalog.get, clock=lambda: ACTIVE_TIME
        )

    assert not isinstance(caught.value, CouponError)
    assert legacy_check(calculate_invoice_total(invoice))
    legacy_pricing = calculate_invoice_pricing(invoice)
    assert legacy_check(legacy_pricing.total)
    assert legacy_pricing.coupon_discount == 0.0


@pytest.mark.parametrize(
    "kind, value, expected",
    [
        (CouponKind.FIXED, 5, InvoicePricing(82.50, 5.0)),
        (CouponKind.PERCENT, 10, InvoicePricing(79.20, 8.0)),
        (CouponKind.FIXED, 80, InvoicePricing(0.0, 80.0)),
        (CouponKind.FIXED, 100, InvoicePricing(0.0, 80.0)),
        (CouponKind.PERCENT, 100, InvoicePricing(0.0, 80.0)),
    ],
)
def test_valid_coupon_applies_after_invoice_discount_and_before_tax(invoice, kind, value, expected):
    original = deepcopy(invoice)
    catalog = {"SAVE": Coupon(kind, value, EXPIRY, minimum_eligible_amount=80)}
    result = calculate_invoice_pricing(
        invoice, coupon_code="SAVE", lookup_coupon=catalog.get, clock=lambda: ACTIVE_TIME
    )
    assert result == expected
    assert invoice == original


@pytest.mark.parametrize(
    "catalog, now, error_code, wire_code",
    [
        ({}, ACTIVE_TIME, CouponErrorCode.NOT_FOUND, "coupon_not_found"),
        (
            {"SAVE": Coupon(CouponKind.FIXED, 5, EXPIRY)},
            EXPIRY,
            CouponErrorCode.EXPIRED,
            "coupon_expired",
        ),
        (
            {"SAVE": Coupon(CouponKind.FIXED, 5, EXPIRY)},
            EXPIRY + timedelta(microseconds=1),
            CouponErrorCode.EXPIRED,
            "coupon_expired",
        ),
        (
            {"SAVE": Coupon(CouponKind.FIXED, 5, EXPIRY, minimum_eligible_amount=80.01)},
            ACTIVE_TIME,
            CouponErrorCode.INELIGIBLE,
            "coupon_ineligible",
        ),
    ],
)
def test_coupon_rejection_preserves_invoice(invoice, catalog, now, error_code, wire_code):
    original = deepcopy(invoice)
    with pytest.raises(CouponError) as caught:
        calculate_invoice_pricing(
            invoice, coupon_code="SAVE", lookup_coupon=catalog.get, clock=lambda: now
        )
    assert caught.value.code is error_code
    assert caught.value.code.value == wire_code
    assert invoice == original
    assert calculate_invoice_total(invoice) == 88.0


@pytest.mark.parametrize(
    "kind, value, expected",
    [
        (CouponKind.FIXED, 0.125, InvoicePricing(1.22, 0.12)),
        (CouponKind.PERCENT, 50, InvoicePricing(0.67, 0.62)),
    ],
)
def test_coupon_rounding(kind, value, expected):
    invoice = Invoice("INV-ROUNDING", [LineItem("Metered", 3, 0.41)], tax_rate=0.1)
    catalog = {"SAVE": Coupon(kind, value, EXPIRY)}
    assert calculate_invoice_pricing(
        invoice, coupon_code="SAVE", lookup_coupon=catalog.get, clock=lambda: ACTIVE_TIME
    ) == expected


def test_fixed_coupon_on_zero_eligible_amount():
    coupon = Coupon(CouponKind.FIXED, 10, EXPIRY)
    result = calculate_invoice_pricing(
        Invoice("INV-EMPTY"), coupon_code="SAVE", lookup_coupon={"SAVE": coupon}.get,
        clock=lambda: ACTIVE_TIME,
    )
    assert result == InvoicePricing(0.0, 0.0)
