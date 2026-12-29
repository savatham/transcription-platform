"""What the speakers of a transcript are called."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Speaker:
    number: int
    name: str | None  # None until the user gives them one


@dataclass(frozen=True)
class Speakers:
    version: int
    items: list[Speaker]

    def labels(self) -> dict[int, str]:
        """What to write above their paragraphs. Nothing if there is only one, without a name."""
        if len(self.items) == 1 and self.items[0].name is None:
            return {self.items[0].number: ""}
        return {speaker.number: _label(speaker) for speaker in self.items}

    def renamed(self, names: Mapping[int, str | None]) -> "Speakers":
        items = [Speaker(s.number, names.get(s.number, s.name)) for s in self.items]
        # Typing the automatic name brings it back, instead of storing it.
        items = [
            Speaker(s.number, None if s.name == _automatic_name(s.number) else s.name)
            for s in items
        ]
        return Speakers(self.version, items)

    def has_name_twice(self) -> bool:
        return len({_label(speaker).casefold() for speaker in self.items}) < len(self.items)


def _automatic_name(number: int) -> str:
    return f"Speaker {number}"


def _label(speaker: Speaker) -> str:
    return speaker.name or _automatic_name(speaker.number)
