from decimal import Decimal

import pytest

from shop.pricing import apply_discount


def test_apply_discount():
    assert apply_discount(amount=Decimal("200"), percent=10) == Decimal("180.00")


def test_fail_apply_discount_above_limit():
    with pytest.raises(ValueError, match="between 0 and 50"):
        apply_discount(amount=Decimal("200"), percent=60)
