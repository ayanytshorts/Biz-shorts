"""Urdu text helpers for Thela Hisaab.

Provides Pakistani number formatting, Urdu number words, and safe token filling.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

_TOKEN_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")

# Urdu cardinal words from zero through ninety-nine.
_URDU_0_99 = [
    "صفر", "ایک", "دو", "تین", "چار", "پانچ", "چھ", "سات", "آٹھ", "نو",
    "دس", "گیارہ", "بارہ", "تیرہ", "چودہ", "پندرہ", "سولہ", "سترہ", "اٹھارہ", "انیس",
    "بیس", "اکیس", "بائیس", "تئیس", "چوبیس", "پچیس", "چھبیس", "ستائیس", "اٹھائیس", "انتیس",
    "تیس", "اکتیس", "بتیس", "تینتیس", "چونتیس", "پینتیس", "چھتیس", "سینتیس", "اڑتیس", "انتالیس",
    "چالیس", "اکتالیس", "بیالیس", "تینتالیس", "چوالیس", "پینتالیس", "چھیالیس", "سینتالیس", "اڑتالیس", "انچاس",
    "پچاس", "اکیاون", "باون", "ترپن", "چون", "پچپن", "چھپن", "ستاون", "اٹھاون", "انسٹھ",
    "ساٹھ", "اکسٹھ", "باسٹھ", "تریسٹھ", "چونسٹھ", "پینسٹھ", "چھیاسٹھ", "سڑسٹھ", "اڑسٹھ", "انہتر",
    "ستر", "اکہتر", "بہتر", "تہتر", "چوہتر", "پچھتر", "چھہتر", "ستتر", "اٹھہتر", "اناسی",
    "اسی", "اکیاسی", "بیاسی", "تراسی", "چوراسی", "پچاسی", "چھیاسی", "ستاسی", "اٹھاسی", "نواسی",
    "نوے", "اکانوے", "بانوے", "ترانوے", "چورانوے", "پچانوے", "چھیانوے", "ستانوے", "اٹھانوے", "ننانوے",
]


def _as_decimal(value: Any) -> Decimal:
    try:
        number = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(0)
    if not number.is_finite():
        return Decimal(0)
    return number


def fmt_num(value: Any) -> str:
    """Format numbers with Pakistani comma grouping (e.g. 12,34,567)."""
    number = _as_decimal(value)
    sign = "-" if number < 0 else ""
    number = abs(number)

    rounded = number.quantize(Decimal("1")) if number == number.to_integral_value() else number.normalize()
    raw = format(rounded, "f")
    whole, dot, fraction = raw.partition(".")

    if len(whole) > 3:
        last_three = whole[-3:]
        rest = whole[:-3]
        groups = []
        while rest:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        whole = ",".join(groups + [last_three])

    return sign + whole + (dot + fraction if dot and fraction else "")


def _under_thousand(n: int) -> str:
    parts = []
    hundreds, remainder = divmod(n, 100)
    if hundreds:
        parts.append(_URDU_0_99[hundreds])
        parts.append("سو")
    if remainder:
        parts.append(_URDU_0_99[remainder])
    return " ".join(parts)


def number_to_urdu_words(value: Any) -> str:
    """Convert an integer to Urdu words using lakh/crore grouping."""
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        return str(value)

    if n < 0:
        return "منفی " + number_to_urdu_words(abs(n))
    if n < 100:
        return _URDU_0_99[n]
    if n < 1000:
        return _under_thousand(n)

    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)

    if crore:
        parts.extend([number_to_urdu_words(crore), "کروڑ"])
    if lakh:
        parts.extend([number_to_urdu_words(lakh), "لاکھ"])
    if thousand:
        parts.extend([number_to_urdu_words(thousand), "ہزار"])
    if n:
        parts.append(_under_thousand(n))
    return " ".join(parts) if parts else _URDU_0_99[0]


def tokens_in(text: Any) -> set[str]:
    """Return unresolved template token names from a string."""
    return set(_TOKEN_RE.findall(str(text)))


def fill(
    template: Any,
    nums: Mapping[str, Any] | None = None,
    texts: Mapping[str, Any] | None = None,
    lang: str = "roman",
) -> str:
    """Replace {tokens}; Urdu narration gets number words, Roman captions get digits."""
    nums = nums or {}
    texts = texts or {}
    language = (lang or "roman").lower()
    source = str(template)

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in texts:
            return str(texts[key])
        if key in nums:
            value = nums[key]
            if language in ("ur", "urdu", "urdu-script"):
                return number_to_urdu_words(value)
            return fmt_num(value)
        return match.group(0)

    return _TOKEN_RE.sub(replace, source)


# Friendly aliases for scripts that prefer a shorter function name.
num_to_urdu_words = number_to_urdu_words
urdu_number_words = number_to_urdu_words
