from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from itertools import combinations
from typing import Mapping, Sequence

from .hand_eval import HAND_TYPE_INFO, HandType, PlayEvaluation, evaluate_play
from .models import Card, GameHud


class ActionKind(str, Enum):
    PLAY = "play"
    DISCARD = "discard"
    STOP = "stop"


@dataclass(frozen=True)
class Decision:
    kind: ActionKind
    card_indices: tuple[int, ...]
    evaluation: PlayEvaluation | None
    reason: str


STRONG_HAND_TYPES = {
    HandType.STRAIGHT,
    HandType.FLUSH,
    HandType.FULL_HOUSE,
    HandType.FOUR_OF_A_KIND,
    HandType.STRAIGHT_FLUSH,
}


@dataclass(frozen=True)
class _Candidate:
    indices: tuple[int, ...]
    evaluation: PlayEvaluation


def _best_play(
    cards: Sequence[Card],
    levels: Mapping[HandType, int] | None,
) -> _Candidate | None:
    best: _Candidate | None = None
    max_cards = min(5, len(cards))
    for size in range(1, max_cards + 1):
        for combo in combinations(range(len(cards)), size):
            selected = [cards[i] for i in combo]
            evaluation = evaluate_play(selected, levels)
            candidate = _Candidate(tuple(combo), evaluation)
            if best is None:
                best = candidate
                continue
            key = (
                evaluation.score,
                HAND_TYPE_INFO[evaluation.hand_type].order,
                -len(combo),
            )
            best_key = (
                best.evaluation.score,
                HAND_TYPE_INFO[best.evaluation.hand_type].order,
                -len(best.indices),
            )
            if key > best_key:
                best = candidate
    return best


def choose_action(
    hud: GameHud,
    cards: Sequence[Card],
    levels: Mapping[HandType, int] | None = None,
) -> Decision:
    """Choose one action for the current hand.

    MVP behavior:
    - finish the round immediately when the best play can reach the target;
    - otherwise use a discard to replace non-scoring cards of a low hand;
    - with no discards left, play the best available hand.
    """
    if not cards or hud.plays_left <= 0:
        return Decision(ActionKind.STOP, (), None, "没有可用的手牌或出牌次数")

    best = _best_play(cards, levels)
    assert best is not None

    if hud.current_score + best.evaluation.score >= hud.target_score:
        return Decision(
            ActionKind.PLAY,
            best.indices,
            best.evaluation,
            "本次出牌即可达到回合目标",
        )

    if hud.discards_left <= 0:
        return Decision(
            ActionKind.PLAY,
            best.indices,
            best.evaluation,
            "已无弃牌次数，打出当前最佳牌型",
        )

    if best.evaluation.hand_type in STRONG_HAND_TYPES:
        return Decision(
            ActionKind.PLAY,
            best.indices,
            best.evaluation,
            "当前已是高价值牌型，优先打出而非拆散",
        )

    keep = set(best.indices)
    discard_candidates = [i for i in range(len(cards)) if i not in keep]
    if not discard_candidates:
        return Decision(
            ActionKind.PLAY,
            best.indices,
            best.evaluation,
            "没有可替换的牌，打出当前最佳牌型",
        )

    discard = sorted(
        discard_candidates,
        key=lambda i: (cards[i].chip_value, cards[i].rank),
    )[:5]
    return Decision(
        ActionKind.DISCARD,
        tuple(sorted(discard)),
        None,
        f"保留牌型 {best.evaluation.hand_name}，弃掉低价值牌以寻找提升",
    )
