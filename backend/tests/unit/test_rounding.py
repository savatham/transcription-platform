import pytest

from app.modules.minutes.rounding import minutes_for


@pytest.mark.parametrize(
    ("seconds", "minutes"),
    [(0.4, 1), (59.9, 1), (60, 1), (60.9, 1), (61, 2), (600.07, 10), (601, 11), (7200, 120)],
)
def test_full_minutes_are_charged_as_the_user_sees_the_length(seconds: float, minutes: int) -> None:
    assert minutes_for(seconds) == minutes
