"""Money is always an integer number of paise. Never floats.

Formatting uses Indian digit grouping (₹1,00,000.00).
"""


def rupees(amount: int) -> int:
    """Convert whole rupees to paise: rupees(3500) == 350000."""
    if not isinstance(amount, int):
        raise TypeError("rupees() takes an int; money is never a float")
    return amount * 100


def format_inr(paise: int | None) -> str | None:
    if paise is None:
        return None
    if not isinstance(paise, int):
        raise TypeError("money must be integer paise")
    sign = "-" if paise < 0 else ""
    paise = abs(paise)
    whole, frac = divmod(paise, 100)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return f"{sign}₹{s}.{frac:02d}"
