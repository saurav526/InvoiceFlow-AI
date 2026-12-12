"""Shared Indian Rupee (INR) paise-exact arithmetic and formatting utilities."""

from decimal import ROUND_HALF_UP, Decimal


def to_paise(amount: Decimal | int | str | None) -> int:
    """Convert a rupee Decimal/int/string amount into exact integer paise."""
    if amount is None:
        return 0
    dec = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(dec * 100)


def from_paise(paise: int | None) -> Decimal:
    """Convert integer paise to Decimal rupees with 2 decimal places."""
    if paise is None:
        return Decimal("0.00")
    return (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def convert_to_inr_paise(
    amount: Decimal | int | str,
    exchange_rate: Decimal | str = Decimal("1.0"),
) -> int:
    """Convert a foreign-currency amount to INR paise using the given exchange rate."""
    dec_amt = Decimal(str(amount))
    dec_rate = Decimal(str(exchange_rate))
    return to_paise(dec_amt * dec_rate)


def _indian_group_integer(num_str: str) -> str:
    """Apply Indian 3,2,2,... digit grouping to an integer string."""
    if len(num_str) <= 3:
        return num_str
    last_three = num_str[-3:]
    rest = num_str[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    return ",".join(reversed(groups)) + "," + last_three


def format_inr(paise: int | None) -> str:
    """Format integer paise as Indian Rupees with lakh/crore grouping (e.g. ₹12,34,567.50)."""
    val = paise or 0
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    rupees = abs_val // 100
    rem_paise = abs_val % 100
    grouped = _indian_group_integer(str(rupees))
    return f"{sign}₹{grouped}.{rem_paise:02d}"


def format_inr_compact(paise: int | None) -> str:
    """Format integer paise into compact Indian units (₹4.2 L, ₹1.8 Cr) for KPIs/charts."""
    val = paise or 0
    sign = "-" if val < 0 else ""
    rupees = abs(Decimal(val) / Decimal(100))
    if rupees >= Decimal("10000000"):
        cr = (rupees / Decimal("10000000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return f"{sign}₹{cr} Cr"
    if rupees >= Decimal("100000"):
        lakh = (rupees / Decimal("100000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return f"{sign}₹{lakh} L"
    if rupees >= Decimal("1000"):
        k = (rupees / Decimal("1000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return f"{sign}₹{k} K"
    return format_inr(val)
