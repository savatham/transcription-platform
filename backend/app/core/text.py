"""Checks for text that arrives from outside."""

# Left-to-right marks and their like are not among them: right-to-left languages need those.
_OVERRIDES = dict.fromkeys(map(ord, "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"))


def without_overrides(value: str) -> str:
    """Without characters that make a text look different from what it says."""
    return value.translate(_OVERRIDES)


def complete_text(value: str) -> str:
    """For Pydantic: refuse half characters, which JSON can smuggle in and no database can store."""
    if any("\ud800" <= character <= "\udfff" for character in value):
        raise ValueError("contains an incomplete character")
    return value
