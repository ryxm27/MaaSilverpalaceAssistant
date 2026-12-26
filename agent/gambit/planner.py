from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from itertools import combinations
from typing import Mapping, Sequence

from .hand_eval import (
    HAND_TYPE_INFO,
    HandType,
    PlayEvaluation,
    ScoringContext,
    evaluate_play,
)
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
    context: ScoringContext,
) -> _Candidate | None:
    best: _Candidate | None = None
    max_cards = min(5, len(cards))
    for size in range(1, max_cards + 1):
        for combo in combinations(range(len(cards)), size):
            selected = [cards[i] for i in combo]
            evaluation = evaluate_play(selected, context=context)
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
    context: ScoringContext | None = None,
) -> Decision:
    """Choose one action for the current hand.

    The evaluation uses the informant-aware scoring context (if supplied) and
    the current HUD's remaining play/discard counts, so effects such as
    节俭/穷途之冠/最后一战 are accounted for.

    Heuristic:
    - finish the round immediately when the best play can reach the target;
    - with no discards left, play the best available hand;
    - play when the best hand already meets the average score still needed;
    - play a strong hand type instead of breaking it up;
    - otherwise use a discard to replace low-value cards.
    """
    if not cards or hud.plays_left <= 0:
        return Decision(ActionKind.STOP, (), None, "没有可用的手牌或出牌次数")

    ctx = context or ScoringContext()
    if levels is not None:
        ctx = replace(ctx, levels=dict(levels))
    ctx = ctx.with_hud(hud)
    best = _best_play(cards, ctx)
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

    gap = hud.target_score - hud.current_score
    plays_left = max(1, hud.plays_left)
    average_needed = (gap + plays_left - 1) // plays_left
    if best.evaluation.score >= average_needed:
        return Decision(
            ActionKind.PLAY,
            best.indices,
            best.evaluation,
            "本次得分已达到剩余出牌的平均需求",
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
