import json
from unittest.mock import Mock

import pytest

from billing.api import bill_invoice
from billing.api_contract import (
    BillingCore,
    CouponFailure,
    CouponRejected,
    InvoiceAmounts,
)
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
    core.return_value = InvoiceAmounts(total=110.0)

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
    core.return_value = InvoiceAmounts(total=79.87, discount_amount=discount_amount)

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
    ("reason", "code", "message"),
    [
        (CouponFailure.NOT_FOUND, "coupon_not_found", "Coupon not found."),
        (CouponFailure.EXPIRED, "coupon_expired", "Coupon has expired."),
        (
            CouponFailure.INELIGIBLE,
            "coupon_ineligible",
            "Invoice is not eligible for this coupon.",
        ),
    ],
)
def test_coupon_business_failure_mapping(
    payload: dict,
    core: Mock,
    reason: CouponFailure,
    code: str,
    message: str,
) -> None:
    core.side_effect = CouponRejected(reason)

    status, body = bill_invoice({**payload, "coupon_code": "PROMO"}, core=core)

    assert status == 422
    assert body == {"error": {"code": code, "message": message}}
