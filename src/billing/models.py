from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class LineItem:
    """Represents a single billable item on an invoice."""

    name: str
    quantity: int
    unit_price: float

    def __post_init__(self) -> None:
        if self.quantity < 0:
            raise ValueError("quantity must be non-negative")
        if self.unit_price < 0:
            raise ValueError("unit_price must be non-negative")


@dataclass
class Invoice:
    """Represents a customer invoice with line items and optional discount/tax."""

    invoice_id: str
    items: list[LineItem] = field(default_factory=list)
    discount_percent: float = 0.0
    tax_rate: float = 0.0
