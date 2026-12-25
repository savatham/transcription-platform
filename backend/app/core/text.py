"""Checks for text that arrives from outside."""


def complete_text(value: str) -> str:
    """For Pydantic: refuse half characters, which JSON can smuggle in and no database can store."""
    if any("\ud800" <= character <= "\udfff" for character in value):
        raise ValueError("contains an incomplete character")
    return value
