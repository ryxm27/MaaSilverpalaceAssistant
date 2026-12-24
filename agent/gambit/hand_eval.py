from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Sequence

from .models import Card


class HandType(Enum):
    HIGH_CARD = "high_card"
    ONE_PAIR = "one_pair"
    TWO_PAIR = "two_pair"
    THREE_OF_A_KIND = "three_of_a_kind"
    STRAIGHT = "straight"
    FLUSH = "flush"
    FULL_HOUSE = "full_house"
    FOUR_OF_A_KIND = "four_of_a_kind"
    STRAIGHT_FLUSH = "straight_flush"


@dataclass(frozen=True)
class HandTypeInfo:
    display: str
    base_chips: int
    base_mult: int
    chips_per_level: int
    mult_per_level: int
    order: int


HAND_TYPE_INFO: Mapping[HandType, HandTypeInfo] = {
    HandType.HIGH_CARD: HandTypeInfo("散证", 10, 1, 10, 2, 0),
    HandType.ONE_PAIR: HandTypeInfo("成对", 30, 2, 15, 2, 1),
    HandType.TWO_PAIR: HandTypeInfo("双发", 40, 2, 20, 2, 2),
    HandType.THREE_OF_A_KIND: HandTypeInfo("三方", 40, 3, 20, 2, 3),
    HandType.STRAIGHT: HandTypeInfo("连环", 40, 4, 30, 3, 4),
    HandType.FLUSH: HandTypeInfo("同族", 50, 6, 15, 3, 5),
    HandType.FULL_HOUSE: HandTypeInfo("三二互证", 60, 6, 25, 3, 6),
    HandType.FOUR_OF_A_KIND: HandTypeInfo("四家族", 80, 8, 40, 4, 7),
    HandType.STRAIGHT_FLUSH: HandTypeInfo("族中秘闻", 100, 10, 40, 5, 8),
}


def base_values(hand_type: HandType, level: int = 1) -> tuple[int, int]:
    """Return (base chips, base mult) of a hand type at the given level."""
    if level < 1:
        raise ValueError(f"invalid hand level: {level}")
    info = HAND_TYPE_INFO[hand_type]
    extra = level - 1
    return (
        info.base_chips + extra * info.chips_per_level,
        info.base_mult + extra * info.mult_per_level,
    )


@dataclass(frozen=True)
class PlayEvaluation:
    hand_type: HandType
    scoring_positions: tuple[int, ...]
    chips: int
    mult: int
    score: int

    @property
    def hand_name(self) -> str:
        return HAND_TYPE_INFO[self.hand_type].display


def _is_straight(ranks: Sequence[int]) -> bool:
    if len(ranks) != 5 or len(set(ranks)) != 5:
        return False
    ordered = sorted(ranks)
    if ordered[-1] - ordered[0] == 4:
        return True
    # Ace can be low in A-2-3-4-5.
    return set(ordered) == {2, 3, 4, 5, 14}


def evaluate_play(
    cards: Sequence[Card],
    levels: Mapping[HandType, int] | None = None,
) -> PlayEvaluation:
    """Evaluate a selected play (1..5 cards) using the base game rules.

    This first version intentionally models only hand-type values, levels,
    and card rumor values. Informant/seal/extra-effect modifiers are added
    separately once their state is tracked.
    """
    if not 1 <= len(cards) <= 5:
        raise ValueError("a play must contain between 1 and 5 cards")

    rank_counts = Counter(card.rank for card in cards)
    suits = {card.suit for card in cards}
    is_flush = len(cards) == 5 and len(suits) == 1
    is_straight = len(cards) == 5 and _is_straight([card.rank for card in cards])
    counts = sorted(rank_counts.values(), reverse=True)

    if is_flush and is_straight:
        hand_type = HandType.STRAIGHT_FLUSH
        scoring = tuple(range(len(cards)))
    elif counts[0] == 4:
        hand_type = HandType.FOUR_OF_A_KIND
        target_rank = next(rank for rank, count in rank_counts.items() if count == 4)
        scoring = tuple(i for i, card in enumerate(cards) if card.rank == target_rank)
    elif len(cards) == 5 and counts == [3, 2]:
        hand_type = HandType.FULL_HOUSE
        scoring = tuple(range(len(cards)))
    elif is_flush:
        hand_type = HandType.FLUSH
        scoring = tuple(range(len(cards)))
    elif is_straight:
        hand_type = HandType.STRAIGHT
        scoring = tuple(range(len(cards)))
    elif counts[0] == 3:
        hand_type = HandType.THREE_OF_A_KIND
        target_rank = next(rank for rank, count in rank_counts.items() if count == 3)
        scoring = tuple(i for i, card in enumerate(cards) if card.rank == target_rank)
    elif sum(1 for count in rank_counts.values() if count >= 2) >= 2:
        hand_type = HandType.TWO_PAIR
        scoring = tuple(
            i for i, card in enumerate(cards) if rank_counts[card.rank] >= 2
        )
    elif counts[0] >= 2:
        hand_type = HandType.ONE_PAIR
        target_rank = next(rank for rank, count in rank_counts.items() if count >= 2)
        scoring = tuple(i for i, card in enumerate(cards) if card.rank == target_rank)
    else:
        hand_type = HandType.HIGH_CARD
        highest = max(card.rank for card in cards)
        scoring = (next(i for i, card in enumerate(cards) if card.rank == highest),)

    level = (levels or {}).get(hand_type, 1)
    base_chips, mult = base_values(hand_type, level)
    chips = base_chips + sum(cards[i].chip_value for i in scoring)
    return PlayEvaluation(
        hand_type=hand_type,
        scoring_positions=scoring,
        chips=chips,
        mult=mult,
        score=chips * mult,
    )
