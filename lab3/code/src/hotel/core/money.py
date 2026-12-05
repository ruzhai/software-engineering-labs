"""金额换算。

库里一律存整数分。用 Decimal 解析用户输入的元，避免 0.1 + 0.2 这类误差。
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, DecimalException

from hotel.core.errors import ValidationError


def yuan_to_cents(value: str | int | Decimal) -> int:
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValidationError("金额必须是有限数字", field="amount")
        if amount < 0:
            raise ValidationError("金额不能为负", field="amount")
        if amount > Decimal("92233720368547758.07"):
            raise ValidationError("金额过大", field="amount")
        cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return cents
    except (DecimalException, ValueError, OverflowError) as exc:
        raise ValidationError("金额格式不正确或超出范围", field="amount") from exc


def cents_to_yuan(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def format_cents(cents: int) -> str:
    return f"¥{cents_to_yuan(cents)}"
