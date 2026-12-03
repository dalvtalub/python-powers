from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from shop.pricing import apply_discount


class OrderStatus(StrEnum):
    NEW = "new"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class LineItem:
    sku: str
    quantity: int
    unit_price: Decimal


@dataclass
class Order:
    order_id: int
    items: list[LineItem] = field(default_factory=list)
    status: OrderStatus = OrderStatus.NEW
    discount_percent: int = 0

    def total(self) -> Decimal:
        subtotal = sum((item.unit_price * item.quantity for item in self.items), Decimal(0))
        return apply_discount(amount=subtotal, percent=self.discount_percent)


def parse_amount(raw: str) -> Decimal:
    try:
        return Decimal(raw)
    except InvalidOperation as error:
        raise ValueError(f"Invalid amount: {raw!r}") from error


def create_line_item(sku: str, quantity: int, unit_price: str) -> LineItem:
    if quantity <= 0:
        raise ValueError(f"Quantity must be positive, got {quantity}")
    return LineItem(sku=sku.strip().upper(), quantity=quantity, unit_price=parse_amount(unit_price))
