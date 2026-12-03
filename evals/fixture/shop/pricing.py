from decimal import Decimal

MAX_DISCOUNT_PERCENT = 50


def apply_discount(amount: Decimal, percent: int) -> Decimal:
    if not 0 <= percent <= MAX_DISCOUNT_PERCENT:
        raise ValueError(f"Discount must be between 0 and {MAX_DISCOUNT_PERCENT}, got {percent}")
    return (amount * (100 - percent) / 100).quantize(Decimal("0.01"))
