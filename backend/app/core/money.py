"""Money is TL with two decimals: `Decimal` in Python, DECIMAL(10,2) in the database."""

from decimal import Decimal


def format_money(value: Decimal) -> str:
    """`1.000,00 TL`; a negative amount has a real minus sign (−500,00 TL)."""
    text = f"{abs(value):,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return f"{'−' if value < 0 else ''}{text} TL"
