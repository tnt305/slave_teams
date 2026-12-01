import json
from datetime import datetime, timezone
from functools import partial
from unittest.mock import Mock

import pytest

from billing.api import bill_invoice
from billing.api_contract import BillingCore
from billing.calculator import InvoicePricing, calculate_invoice_pricing
from billing.coupons import Coupon, CouponError, CouponErrorCode, CouponKind
from billing.models import Invoice, LineItem


@pytest.fixture
def payload() -> dict:
    return {
        "invoice_id": "INV-001",
        "items": [{"name": "Pro Plan", "quantity": 1, "unit_price": 100.0}],
        "tax_rate": 0.1,
    }


@pytest.fixture
def core() -> Mock:
    return Mock(spec=BillingCore)


def test_request_without_coupon_passes_none_and_returns_only_total(
    payload: dict,
    core: Mock,
) -> None:
    core.return_value = InvoicePricing(total=110.0, coupon_discount=0.0)

    status, body = bill_invoice(payload, core=core)

    core.assert_called_once_with(
        Invoice("INV-001", [LineItem("Pro Plan", 1, 100.0)], tax_rate=0.1),
        coupon_code=None,
    )
    assert status == 200
    assert body == {"total": 110.0}


@pytest.mark.parametrize("discount_amount", [12.34, 0.0])
def test_request_with_coupon_preserves_code_and_serializes_core_amounts(
    payload: dict,
    core: Mock,
    discount_amount: float,
) -> None:
    core.return_value = InvoicePricing(total=79.87, coupon_discount=discount_amount)

    status, body = bill_invoice({**payload, "coupon_code": "Summer-15"}, core=core)

    core.assert_called_once_with(
        Invoice("INV-001", [LineItem("Pro Plan", 1, 100.0)], tax_rate=0.1),
        coupon_code="Summer-15",
    )
    assert status == 200
    assert json.loads(json.dumps(body)) == {
        "total": 79.87,
        "discount_amount": discount_amount,
    }


@pytest.mark.parametrize("code", [None, 123, True, [], {}, "", " \t"])
def test_malformed_coupon_is_rejected_before_core(
    payload: dict, core: Mock, code: object
) -> None:
    status, body = bill_invoice({**payload, "coupon_code": code}, core=core)

    assert status == 400
    assert body == {
        "error": {
            "code": "invalid_request",
            "message": "coupon_code must be a non-blank string.",
        },
    }
    core.assert_not_called()


@pytest.mark.parametrize(
    "malformed",
    [None, [], {"invoice_id": 123}, {"invoice_id": "INV-001", "items": [1]}],
)
def test_malformed_invoice_is_rejected_before_core(
    core: Mock, malformed: object
) -> None:
    status, body = bill_invoice(malformed, core=core)

    assert status == 400
    assert body["error"]["code"] == "invalid_request"
    core.assert_not_called()


@pytest.mark.parametrize(
    ("error_code", "code", "message"),
    [
        (CouponErrorCode.NOT_FOUND, "coupon_not_found", "Coupon not found."),
        (CouponErrorCode.EXPIRED, "coupon_expired", "Coupon has expired."),
        (
            CouponErrorCode.INELIGIBLE,
            "coupon_ineligible",
            "Invoice is not eligible for this coupon.",
        ),
    ],
)
def test_coupon_business_failure_mapping(
    payload: dict,
    core: Mock,
    error_code: CouponErrorCode,
    code: str,
    message: str,
) -> None:
    core.side_effect = CouponError(error_code)

    status, body = bill_invoice({**payload, "coupon_code": "PROMO"}, core=core)

    assert status == 422
    assert body == {"error": {"code": code, "message": message}}


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"tax_rate": -1}, "tax_rate must be non-negative."),
        ({"discount_percent": -1}, "discount_percent must be between 0 and 100."),
        ({"discount_percent": 101}, "discount_percent must be between 0 and 100."),
    ],
)
def test_invoice_range_errors_are_invalid_requests(
    payload: dict, core: Mock, fields: dict, message: str
) -> None:
    status, body = bill_invoice({**payload, **fields}, core=core)

    assert status == 400
    assert body == {"error": {"code": "invalid_request", "message": message}}
    core.assert_not_called()


def test_coupon_request_uses_kan4_pricing_and_errors(payload: dict) -> None:
    catalog = {
        "Summer-15": Coupon(CouponKind.FIXED, 15, datetime(2027, 1, 1, tzinfo=timezone.utc))
    }
    core = partial(
        calculate_invoice_pricing,
        lookup_coupon=catalog.get,
        clock=lambda: datetime(2026, 12, 1, tzinfo=timezone.utc),
    )

    assert bill_invoice(payload, core=core) == (200, {"total": 110.0})
    assert bill_invoice({**payload, "coupon_code": "Summer-15"}, core=core) == (
        200,
        {"total": 93.5, "discount_amount": 15.0},
    )
    assert bill_invoice({**payload, "coupon_code": "missing"}, core=core) == (
        422,
        {"error": {"code": "coupon_not_found", "message": "Coupon not found."}},
    )


def test_unrelated_core_validation_error_propagates(payload: dict) -> None:
    with pytest.raises(ValueError, match="lookup_coupon is required"):
        bill_invoice({**payload, "coupon_code": "Summer-15"}, core=calculate_invoice_pricing)
