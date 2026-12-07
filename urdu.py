"""Urdu number words + token filling. Numbers on screen and in the voice both come from here."""
import re

ONES = [
    "صفر", "ایک", "دو", "تین", "چار", "پانچ", "چھ", "سات", "آٹھ", "نو",
    "دس", "گیارہ", "بارہ", "تیرہ", "چودہ", "پندرہ", "سولہ", "سترہ", "اٹھارہ", "انیس",
    "بیس", "اکیس", "بائیس", "تئیس", "چوبیس", "پچیس", "چھبیس", "ستائیس", "اٹھائیس", "انتیس",
    "تیس", "اکتیس", "بتیس", "تینتیس", "چونتیس", "پینتیس", "چھتیس", "سینتیس", "اڑتیس", "انتالیس",
    "چالیس", "اکتالیس", "بیالیس", "تینتالیس", "چوالیس", "پینتالیس", "چھیالیس", "سینتالیس", "اڑتالیس", "انچاس",
    "پچاس", "اکاون", "باون", "ترپن", "چون", "پچپن", "چھپن", "ستاون", "اٹھاون", "انسٹھ",
    "ساٹھ", "اکسٹھ", "باسٹھ", "تریسٹھ", "چونسٹھ", "پینسٹھ", "چھیاسٹھ", "سڑسٹھ", "اڑسٹھ", "انہتر",
    "ستر", "اکہتر", "بہتر", "تہتر", "چوہتر", "پچھتر", "چھہتر", "ستتر", "اٹھہتر", "اناسی",
    "اسی", "اکیاسی", "بیاسی", "تراسی", "چوراسی", "پچاسی", "چھیاسی", "ستاسی", "اٹھاسی", "نواسی",
    "نوے", "اکانوے", "بانوے", "ترانوے", "چورانوے", "پچانوے", "چھیانوے", "ستانوے", "اٹھانوے", "ننانوے",
]
assert len(ONES) == 100


def ur_num(n):
    """Integer -> Urdu words, e.g. 7500 -> 'سات ہزار پانچ سو'."""
    n = int(round(n))
    if n < 0:
        return "منفی " + ur_num(-n)
    if n < 100:
        return ONES[n]
    parts = []
    crore = n // 10_000_000
    lakh = (n // 100_000) % 100
    thou = (n // 1000) % 100
    hund = (n // 100) % 10
    rest = n % 100
    if crore:
        parts.append(ur_num(crore) + " کروڑ")
    if lakh:
        parts.append(ONES[lakh] + " لاکھ")
    if thou:
        parts.append(ONES[thou] + " ہزار")
    if hund:
        parts.append(ONES[hund] + " سو")
    if rest:
        parts.append(ONES[rest])
    return " ".join(parts)


def fmt_num(n):
    """Pakistani/Indian digit grouping: 150000 -> '1,50,000'."""
    n = int(round(n))
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) <= 3:
        return sign + s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ",".join(groups + [tail])


TOKEN_RE = re.compile(r"\{(\w+)\}")


def tokens_in(text):
    return set(TOKEN_RE.findall(text or ""))


def fill(text, nums, texts, mode):
    """mode 'ur': ints -> Urdu words. mode 'roman': ints -> digits. texts are inserted as given."""
    def rep(m):
        k = m.group(1)
        if k in nums:
            return ur_num(nums[k]) if mode == "ur" else fmt_num(nums[k])
        if k in texts:
            return str(texts[k])
        return m.group(0)
    return TOKEN_RE.sub(rep, text or "")


if __name__ == "__main__":
    for v in (0, 7, 21, 100, 150, 1000, 7500, 41600, 100000, 150000, 1250000, 10000000):
        print(v, fmt_num(v), ur_num(v))
