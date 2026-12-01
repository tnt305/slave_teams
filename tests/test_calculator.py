import pytest

from billing import (
    Invoice,
    LineItem,
    apply_discount,
    calculate_invoice_total,
    calculate_subtotal,
)


def test_calculate_subtotal_multiple_items() -> None:
    items = [
        LineItem(name="API Plan", quantity=2, unit_price=19.99),
        LineItem(name="Extra Seats", quantity=3, unit_price=5.00),
    ]
    assert calculate_subtotal(items) == 54.98


def test_calculate_subtotal_empty() -> None:
    assert calculate_subtotal([]) == 0.0


def test_apply_discount_valid() -> None:
    assert apply_discount(100.0, 15.0) == 85.0
    assert apply_discount(100.0, 0.0) == 100.0
    assert apply_discount(100.0, 100.0) == 0.0


@pytest.mark.parametrize("invalid_discount", [-1.0, 101.0])
def test_apply_discount_invalid_raises(invalid_discount: float) -> None:
    with pytest.raises(ValueError, match="discount_percent"):
        apply_discount(100.0, invalid_discount)


def test_calculate_invoice_total_with_discount_and_tax() -> None:
    invoice = Invoice(
        invoice_id="INV-001",
        items=[LineItem(name="Pro Plan", quantity=1, unit_price=100.0)],
        discount_percent=20.0,
        tax_rate=0.1,
    )
    assert calculate_invoice_total(invoice) == 88.0


def test_line_item_negative_quantity_raises() -> None:
    with pytest.raises(ValueError, match="quantity"):
        LineItem(name="Invalid", quantity=-1, unit_price=10.0)
