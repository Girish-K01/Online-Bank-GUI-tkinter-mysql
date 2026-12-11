"""Money is kept as whole cents (int) everywhere, so no fractions are lost to floats."""

from datetime import date
from decimal import Decimal, InvalidOperation

MAX_AMOUNT = 100_000_000  # 1,000,000.00: a sanity cap on any single amount typed in


class BankError(Exception):
    """A rule was broken. The message is written for the person using the app."""


def parse_amount(text: str) -> int:
    """Turn what someone typed ("1,250.50") into cents (125050)."""
    try:
        value = Decimal(text.strip().replace(",", ""))
    except InvalidOperation:
        raise BankError("Enter the amount as a number, like 250 or 99.50.") from None
    if not value.is_finite() or value <= 0:
        raise BankError("Enter an amount greater than zero.")
    if value != value.quantize(Decimal("0.01")):
        raise BankError("Amounts can have at most two decimal places.")
    cents = int(value * 100)
    if cents > MAX_AMOUNT:
        raise BankError(f"The most you can enter at once is {fmt(MAX_AMOUNT)}.")
    return cents


def fmt(cents: int) -> str:
    """125050 -> '1,250.50'"""
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100:,}.{abs(cents) % 100:02d}"


def fmt_date(d: date) -> str:
    return f"{d.day} {d:%b %Y}"
