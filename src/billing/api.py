"""Transport-neutral JSON request/response adapter for invoice billing."""

from __future__ import annotations

from math import isfinite
from typing import Any, Mapping

from billing.api_contract import BillingCore, CouponFailure, CouponRejected
from billing.models import Invoice, LineItem

_COUPON_MESSAGES = {
    CouponFailure.NOT_FOUND: "Coupon not found.",
    CouponFailure.EXPIRED: "Coupon has expired.",
    CouponFailure.INELIGIBLE: "Invoice is not eligible for this coupon.",
}


def _error(status: int, code: str, message: str) -> tuple[int, dict[str, Any]]:
    return status, {"error": {"code": code, "message": message}}


def _money_number(value: object, field: str) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            if isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise ValueError(f"{field} must be a finite number.")


def _parse_invoice(payload: Mapping[str, Any]) -> Invoice:
    invoice_id = payload.get("invoice_id")
    if not isinstance(invoice_id, str):
        raise TypeError("invoice_id must be a string.")

    raw_items = payload.get("items", [])
    if not isinstance(raw_items, list):
        raise TypeError("items must be an array.")

    items = []
    for index, item in enumerate(raw_items):
        field = f"items[{index}]"
        if not isinstance(item, Mapping):
            raise TypeError(f"{field} must be an object.")
        name = item.get("name")
        quantity = item.get("quantity")
        if not isinstance(name, str) or type(quantity) is not int:
            raise ValueError(f"{field} requires a string name and integer quantity.")
        unit_price = _money_number(item.get("unit_price"), f"{field}.unit_price")
        items.append(LineItem(name=name, quantity=quantity, unit_price=unit_price))

    return Invoice(
        invoice_id=invoice_id,
        items=items,
        discount_percent=_money_number(
            payload.get("discount_percent", 0.0), "discount_percent"
        ),
        tax_rate=_money_number(payload.get("tax_rate", 0.0), "tax_rate"),
    )


def bill_invoice(payload: object, *, core: BillingCore) -> tuple[int, dict[str, Any]]:
    """Accept decoded JSON and return an HTTP status and JSON-serializable body."""
    if not isinstance(payload, Mapping):
        return _error(400, "invalid_request", "Request must be a JSON object.")

    coupon_code = payload.get("coupon_code")
    if "coupon_code" in payload and (
        not isinstance(coupon_code, str) or not coupon_code.strip()
    ):
        return _error(400, "invalid_request", "coupon_code must be a non-blank string.")

    try:
        invoice = _parse_invoice(payload)
    except (TypeError, ValueError) as exc:
        return _error(400, "invalid_request", str(exc))

    try:
        amounts = core(invoice, coupon_code=coupon_code)
    except CouponRejected as exc:
        return _error(422, exc.reason.value, _COUPON_MESSAGES[exc.reason])

    body = {"total": amounts.total}
    if coupon_code is not None:
        body["discount_amount"] = amounts.discount_amount
    return 200, body
