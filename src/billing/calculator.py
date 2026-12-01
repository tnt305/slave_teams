from __future__ import annotations

from billing.models import Invoice, LineItem


def calculate_subtotal(items: list[LineItem]) -> float:
    """Return the sum of quantity * unit_price for all line items."""
    return round(sum(item.quantity * item.unit_price for item in items), 2)


def apply_discount(amount: float, discount_percent: float) -> float:
    """Apply a percentage discount (0-100) to an amount."""
    if not 0.0 <= discount_percent <= 100.0:
        raise ValueError("discount_percent must be between 0 and 100")
    return round(amount * (1.0 - discount_percent / 100.0), 2)


def calculate_invoice_total(invoice: Invoice) -> float:
    """Compute final invoice total after discount and tax."""
    if invoice.tax_rate < 0:
        raise ValueError("tax_rate must be non-negative")
    subtotal = calculate_subtotal(invoice.items)
    discounted = apply_discount(subtotal, invoice.discount_percent)
    return round(discounted * (1.0 + invoice.tax_rate), 2)
