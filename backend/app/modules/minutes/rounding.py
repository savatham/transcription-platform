"""How many minutes a recording costs."""

from math import ceil


def minutes_for(seconds: float) -> int:
    """Rounded up to full minutes.

    Parts of a second do not count: a recording of ten minutes often measures a little more, and
    users see it as 10:00.
    """
    return max(1, ceil(int(seconds) / 60))
