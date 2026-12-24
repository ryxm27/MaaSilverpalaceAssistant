from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Suit(str, Enum):
    ROSE = "rose"
    FEATHER = "feather"
    SNOWFLAKE = "snowflake"
    MOON = "moon"


RANK_LABELS = {
    2: "2",
    3: "3",
    4: "4",
    5: "5",
    6: "6",
    7: "7",
    8: "8",
    9: "9",
    10: "10",
    11: "J",
    12: "Q",
    13: "K",
    14: "A",
}
RANK_VALUES = {label: rank for rank, label in RANK_LABELS.items()}


@dataclass(frozen=True)
class Card:
    rank: int
    suit: Suit

    def __post_init__(self) -> None:
        if self.rank not in RANK_LABELS:
            raise ValueError(f"invalid rank: {self.rank}")

    @property
    def chip_value(self) -> int:
        """The rumor value of this card when it scores."""
        if self.rank == 14:  # Ace
            return 11
        if self.rank >= 11:  # J / Q / K
            return 10
        return self.rank

    @property
    def label(self) -> str:
        return RANK_LABELS[self.rank]

    def __str__(self) -> str:
        return f"{self.label}{self.suit.value[:1].upper()}"


@dataclass(frozen=True)
class GameHud:
    round_index: int
    round_total: int
    current_score: int
    target_score: int
    plays_left: int
    discards_left: int
    insider_info: int
    informants: int
    informant_cap: int
    seals: int
    seal_cap: int
    hand_count: Optional[int]
    deck_count: Optional[int]
    play_box: Optional[tuple[int, int, int, int]] = None
    discard_box: Optional[tuple[int, int, int, int]] = None


class RecognitionError(RuntimeError):
    """Raised when a required piece of game state cannot be recognized safely."""
