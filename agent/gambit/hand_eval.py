from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Mapping, Sequence, Union

from .informants import (
    COUNTER_EFFECTS,
    RULE_TRIGGERS,
    CounterEffect,
    InformantEffect,
    InformantTrait,
    resolve_informants,
    resolve_informant_trait,
)
from .models import Card, GameHud, Suit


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
class ScoringContext:
    """Everything besides the cards that can change a play's score.

    This mirrors the inputs of the reference calculator
    (https://silverniawiki.com/zh-hans/scarlet-gambit): hand-type levels,
    checked informants, extra 传闻/可信度/可信度乘数, and the remaining
    discard/play counts used by informants such as 节俭/穷途之冠/最后一战.

    ``informant_counts`` carries run-level counters for the extended whitelist
    informants (growth triggers, rerolls, discarded face cards, etc.).
    ``informant_traits`` maps an informant id to its attached trait name
    (恐惧/狡猾/愉悦/狂热) or :class:`InformantTrait`.  Card seals and card
    enhancements are still not tracked in-game; pass their displayed totals
    through ``extra_chips``, ``extra_mult`` and ``extra_multiplier``.
    """

    levels: Mapping[HandType, int] = field(default_factory=dict)
    informants: tuple[InformantEffect, ...] = ()
    extra_chips: float = 0
    extra_mult: float = 0
    extra_multiplier: float = 1.0
    discards_left: int = 4
    plays_left: int = 4
    informant_counts: Mapping[int, int] = field(default_factory=dict)
    informant_traits: Mapping[int, Union[str, InformantTrait]] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:
        levels: dict[HandType, int] = {}
        for hand_type, level in self.levels.items():
            if not isinstance(hand_type, HandType):
                raise TypeError(f"invalid hand type: {hand_type!r}")
            if int(level) < 1:
                raise ValueError(f"invalid hand level: {level}")
            levels[hand_type] = int(level)
        object.__setattr__(self, "levels", levels)
        object.__setattr__(self, "informants", resolve_informants(self.informants))
        counts: dict[int, int] = {}
        for informant_id, count in self.informant_counts.items():
            try:
                key = int(informant_id)
                value = int(count)
            except (TypeError, ValueError) as exc:
                raise TypeError(
                    f"invalid informant counter: {informant_id!r}={count!r}"
                ) from exc
            counts[key] = max(0, value)
        object.__setattr__(self, "informant_counts", counts)
        traits: dict[int, InformantTrait] = {}
        for informant_id, trait_ref in self.informant_traits.items():
            try:
                key = int(informant_id)
            except (TypeError, ValueError) as exc:
                raise TypeError(
                    f"invalid informant trait key: {informant_id!r}"
                ) from exc
            traits[key] = resolve_informant_trait(trait_ref)
        object.__setattr__(self, "informant_traits", traits)

    def with_hud(self, hud: GameHud) -> ScoringContext:
        """Return a context with the remaining play/discard counts from the HUD."""
        return replace(
            self,
            discards_left=int(hud.discards_left),
            plays_left=int(hud.plays_left),
        )


@dataclass(frozen=True)
class PlayEvaluation:
    hand_type: HandType
    scoring_positions: tuple[int, ...]
    chips: float
    mult: float
    score: int
    formula: str = ""
    attributes: Mapping[str, int] = field(default_factory=dict)

    @property
    def hand_name(self) -> str:
        return HAND_TYPE_INFO[self.hand_type].display


@dataclass(frozen=True)
class _HandShape:
    hand_type: HandType
    # Positions of cards that score, in the same order the reference
    # calculator produces (which can matter while multiplying).
    act: tuple[int, ...]
    pair: bool
    two: bool
    three: bool
    line: bool
    flush: bool


_SUIT_ORDER: Mapping[Suit, int] = {
    Suit.SNOWFLAKE: 0,
    Suit.FEATHER: 1,
    Suit.ROSE: 2,
    Suit.MOON: 3,
}


def _rules(context: ScoringContext) -> frozenset[str]:
    return frozenset(
        informant.trigger
        for informant in context.informants
        if informant.trigger in RULE_TRIGGERS
    )


def _effective_suit(card: Card, rules: frozenset[str]) -> int:
    """Suit index as seen by the rules (0=雪/羽, 2=蔷/月 when 同盟 is active)."""
    index = _SUIT_ORDER[card.suit]
    if "mix" in rules:
        return 2 if index > 1 else 0
    return index


def _is_run(
    cards: Sequence[Card],
    indices: Sequence[int],
    *,
    step: int,
    low_ace: bool,
) -> bool:
    values = sorted(
        1 if (low_ace and cards[index].rank == 14) else cards[index].rank
        for index in indices
    )
    return all(
        right > left and right - left <= step
        for left, right in zip(values, values[1:])
    )


def _classify(cards: Sequence[Card], rules: frozenset[str]) -> _HandShape:
    """Classify a selected play using the reference calculator's precedence."""
    groups: dict[int, list[int]] = {}
    for index, card in enumerate(cards):
        groups.setdefault(card.rank, []).append(index)
    ordered_groups = sorted(
        groups.items(), key=lambda item: (-len(item[1]), -item[0])
    )
    counts = [len(indices) for _, indices in ordered_groups]
    n0 = counts[0]
    n1 = counts[1] if len(counts) > 1 else 0

    need = 4 if "four" in rules else 5
    step = 2 if "skip" in rules else 1
    total = len(cards)
    every = tuple(range(total))
    if total < need:
        subsets: list[tuple[int, ...]] = []
    elif total > need:
        subsets = [every] + [
            tuple(index for index in every if index != dropped)
            for dropped in every
        ]
    else:
        subsets = [every]

    def same_suit(indices: Sequence[int]) -> bool:
        return len({_effective_suit(cards[i], rules) for i in indices}) == 1

    flush_subset = next(
        (subset for subset in subsets if same_suit(subset)), None
    )
    high_run = next(
        (
            subset
            for subset in subsets
            if _is_run(cards, subset, step=step, low_ace=False)
        ),
        None,
    )
    low_run = None
    if high_run is None:
        low_run = next(
            (
                subset
                for subset in subsets
                if _is_run(cards, subset, step=step, low_ace=True)
            ),
            None,
        )
    run_subset = high_run or low_run

    if flush_subset is not None and run_subset is not None:
        hand_type = HandType.STRAIGHT_FLUSH
        act = tuple(sorted(set(flush_subset) | set(run_subset)))
    elif n0 == 4:
        hand_type = HandType.FOUR_OF_A_KIND
        act = tuple(ordered_groups[0][1])
    elif n0 == 3 and n1 == 2:
        hand_type = HandType.FULL_HOUSE
        act = every
    elif flush_subset is not None:
        hand_type = HandType.FLUSH
        act = tuple(flush_subset)
    elif run_subset is not None:
        hand_type = HandType.STRAIGHT
        act = tuple(run_subset)
    elif n0 == 3:
        hand_type = HandType.THREE_OF_A_KIND
        act = tuple(ordered_groups[0][1])
    elif n0 == 2 and n1 == 2:
        hand_type = HandType.TWO_PAIR
        act = tuple(ordered_groups[0][1]) + tuple(ordered_groups[1][1])
    elif n0 == 2:
        hand_type = HandType.ONE_PAIR
        act = tuple(ordered_groups[0][1])
    else:
        hand_type = HandType.HIGH_CARD
        act = (ordered_groups[0][1][0],)

    if "splash" in rules:
        act = every

    return _HandShape(
        hand_type=hand_type,
        act=act,
        # In-game "包含" is defined by the final hand type:
        # 成对: 四家族、三二互证、三方、双发、成对
        # 双发: 四家族、三二互证、双发
        # 三方: 四家族、三方
        # 同族: 族中秘闻、同族; 连环: 族中秘闻、连环
        pair=hand_type
        in (
            HandType.ONE_PAIR,
            HandType.TWO_PAIR,
            HandType.THREE_OF_A_KIND,
            HandType.FULL_HOUSE,
            HandType.FOUR_OF_A_KIND,
        ),
        two=hand_type
        in (
            HandType.TWO_PAIR,
            HandType.FULL_HOUSE,
            HandType.FOUR_OF_A_KIND,
        ),
        three=hand_type
        in (
            HandType.THREE_OF_A_KIND,
            HandType.FOUR_OF_A_KIND,
        ),
        line=hand_type
        in (HandType.STRAIGHT, HandType.STRAIGHT_FLUSH),
        flush=hand_type
        in (HandType.FLUSH, HandType.STRAIGHT_FLUSH),
    )


def _card_trigger_matches(
    trigger: str, card: Card, rules: frozenset[str]
) -> bool:
    if trigger in ("s0", "s1", "s2", "s3"):
        target = int(trigger[1])
        expected = (2 if target > 1 else 0) if "mix" in rules else target
        return _effective_suit(card, rules) == expected
    if trigger == "odd":
        # Site ranks: A=1, so A/9/7/5/3.
        return card.rank == 14 or card.rank in (3, 5, 7, 9)
    if trigger == "even":
        return card.rank in (2, 4, 6, 8, 10)
    if trigger == "court":
        return "allcourt" in rules or card.rank in (11, 12, 13)
    if trigger == "kq":
        return card.rank in (12, 13)
    if trigger == "plain":
        # Card seals/emotions are not tracked yet, so every card is unenhanced.
        return True
    return False


_LEVEL_EVERY_TARGETS: Mapping[str, HandType] = {
    "two_pair_type": HandType.TWO_PAIR,
}


def _effective_levels(
    context: ScoringContext,
    bonus_levels: Mapping[HandType, int] | None = None,
) -> dict[HandType, int]:
    levels = {hand_type: int(context.levels.get(hand_type, 1)) for hand_type in HandType}
    if bonus_levels:
        for hand_type, bonus in bonus_levels.items():
            if isinstance(hand_type, HandType):
                levels[hand_type] += int(bonus)
    for informant in context.informants:
        if informant.effect != "level_every":
            continue
        target = _LEVEL_EVERY_TARGETS.get(informant.trigger)
        if target is None:
            continue
        every = max(1, int(informant.value or 1))
        levels[target] += (
            int(context.informant_counts.get(informant.id, 0)) // every
        )
    return levels


def _play_attributes(
    shape: _HandShape,
    cards: Sequence[Card],
    rules: frozenset[str],
    context: ScoringContext,
    bonus_levels: Mapping[HandType, int] | None = None,
) -> dict[str, int]:
    act = shape.act
    unscored = len(cards) - len(act)
    suit_counts = Counter(_effective_suit(card, rules) for card in cards)
    levels = _effective_levels(context, bonus_levels)
    return {
        "pair": int(shape.pair),
        "two": int(shape.two),
        "three": int(shape.three),
        "line": int(shape.line),
        "flush": int(shape.flush),
        "off": unscored,
        "drop": int(context.discards_left),
        "off2": int(unscored == 2),
        "keep": int(context.discards_left > 1),
        "last": int(context.plays_left == 1),
        "five": int(len(act) == 5),
        "duo": int(len(act) == 2),
        "band": int(
            shape.line and any(count > 2 for count in suit_counts.values())
        ),
        "apart": int(
            len(act) > 1
            and len({cards[index].rank for index in act}) == len(act)
        ),
        "informants": len(context.informants),
        "sum": sum(levels.values()),
    }


def _fmt_number(value: float) -> str:
    numeric = float(value)
    if numeric.is_integer():
        return str(int(numeric))
    return f"{numeric:g}"


def _attribute_text(trigger: str, count: int) -> str:
    if trigger in ("sum", "drop"):
        return f"{trigger}={count}"
    if count > 1:
        return f"{trigger}×{count}"
    return trigger


def _score(
    cards: Sequence[Card],
    shape: _HandShape,
    rules: frozenset[str],
    context: ScoringContext,
    bonus_levels: Mapping[HandType, int] | None = None,
) -> tuple[float, float, int, str, dict[str, int]]:
    levels = _effective_levels(context, bonus_levels)
    level = levels[shape.hand_type]
    base_chips, base_mult = base_values(shape.hand_type, level)
    chips, mult = base_chips, base_mult
    steps: list[str] = [
        f"基础:{HAND_TYPE_INFO[shape.hand_type].display}Lv{level}"
        f"({_fmt_number(base_chips)}传闻/"
        f"{_fmt_number(base_mult)}可信度)"
    ]
    rule_names = [
        informant.name
        for informant in context.informants
        if informant.trigger in RULE_TRIGGERS
    ]
    if rule_names:
        steps.append("改牌型:" + ",".join(rule_names))

    # The reference keeps non-Q/K cards first and Q/K last (stable within each
    # group), so 加冕's multiplier applies after earlier additions.
    ordered_act = sorted(
        shape.act, key=lambda index: 1 if cards[index].rank in (12, 13) else 0
    )
    for index in ordered_act:
        card = cards[index]
        mine = [
            informant
            for informant in context.informants
            if informant.effect is not None
            and _card_trigger_matches(informant.trigger, card, rules)
        ]
        times = 1 + sum(
            1 for informant in mine if informant.effect == "again"
        )
        again_names = [
            informant.name
            for informant in mine
            if informant.effect == "again"
        ]
        if again_names and times > 1:
            steps.append(
                f"额外触发:{str(card)}因{'+'.join(again_names)}共触发{times}次"
            )
        for pass_index in range(times):
            card_text = str(card)
            if times > 1:
                card_text += f"#{pass_index + 1}"
            pass_parts = [card_text, f"传闻+{_fmt_number(card.chip_value)}"]
            pass_parts.extend(
                f"{informant.name}传闻+{_fmt_number(informant.value or 0)}"
                for informant in mine
                if informant.effect in ("c", "cm")
            )
            pass_parts.extend(
                f"{informant.name}可信度+"
                f"{_fmt_number(informant.extra_value if informant.effect == 'cm' else (informant.value or 0))}"
                for informant in mine
                if informant.effect in ("m", "cm")
            )
            chips += card.chip_value
            for informant in mine:
                if informant.effect in ("c", "cm"):
                    chips += informant.value or 0
                if informant.effect == "m":
                    mult += informant.value or 0
                elif informant.effect == "cm":
                    mult += informant.extra_value
            for informant in mine:
                if informant.effect == "x":
                    value = informant.value if informant.value is not None else 1
                    mult *= value
                    pass_parts.append(
                        f"{informant.name}可信度×{_fmt_number(value)}"
                    )
            steps.append(" ".join(pass_parts))

    attributes = _play_attributes(shape, cards, rules, context, bonus_levels)
    counts = context.informant_counts
    for informant in context.informants:
        effect = informant.effect
        value = informant.value or 0
        if effect in ("c", "m"):
            count = attributes.get(informant.trigger, 0)
            if not count:
                continue
            amount = value * count
            attr_text = _attribute_text(informant.trigger, count)
            if effect == "c":
                chips += amount
                steps.append(
                    f"{informant.name}({attr_text})传闻+{_fmt_number(amount)}"
                )
            else:
                mult += amount
                steps.append(
                    f"{informant.name}({attr_text})可信度+{_fmt_number(amount)}"
                )
        elif effect in ("gc", "gm"):
            # "Argument: this informant gains ..." growth effects permanently
            # accumulate on the informant and contribute to every play.  The
            # current play adds its own trigger count before applying the total.
            prior = int(counts.get(informant.id, 0))
            current = int(attributes.get(informant.trigger, 0))
            total = prior + current
            if total <= 0:
                continue
            amount = value * total
            if effect == "gc":
                chips += amount
                steps.append(
                    f"{informant.name}(累计{total})传闻+{_fmt_number(amount)}"
                )
            else:
                mult += amount
                steps.append(
                    f"{informant.name}(累计{total})可信度+{_fmt_number(amount)}"
                )
        elif effect == "lc":
            amount = value * level
            chips += amount
            steps.append(
                f"{informant.name}(Lv{level})传闻+{_fmt_number(amount)}"
            )
        elif effect == "counter":
            spec: CounterEffect | None = COUNTER_EFFECTS.get(informant.id)
            if spec is None:
                continue
            count = int(counts.get(informant.id, 0))
            if count <= 0:
                continue
            if spec.chips_per:
                amount = spec.chips_per * count
                chips += amount
                steps.append(
                    f"{informant.name}(计数{count})传闻+{_fmt_number(amount)}"
                )
            if spec.mult_per:
                amount = spec.mult_per * count
                mult += amount
                steps.append(
                    f"{informant.name}(计数{count})可信度+{_fmt_number(amount)}"
                )

    # Informant traits are passive per-play effects attached to the owner.
    # Additive traits are applied once per play, before extra/multiplier phases.
    for informant in context.informants:
        trait = context.informant_traits.get(informant.id)
        if trait is None:
            continue
        if trait.effect == "chips":
            chips += trait.value
            steps.append(
                f"{informant.name}({trait.name})"
                f"传闻+{_fmt_number(trait.value)}"
            )
        elif trait.effect == "mult":
            mult += trait.value
            steps.append(
                f"{informant.name}({trait.name})"
                f"可信度+{_fmt_number(trait.value)}"
            )

    # Like the reference, extra additions land after informant additions but
    # before conditional/extra multipliers.
    chips += context.extra_chips
    mult += context.extra_mult
    if context.extra_chips:
        steps.append(f"额外传闻+{_fmt_number(context.extra_chips)}")
    if context.extra_mult:
        steps.append(f"额外可信度+{_fmt_number(context.extra_mult)}")
    for informant in context.informants:
        if informant.effect == "x" and attributes.get(informant.trigger, 0):
            value = informant.value if informant.value is not None else 1
            mult *= value
            steps.append(
                f"{informant.name}({informant.trigger})"
                f"可信度×{_fmt_number(value)}"
            )
        elif informant.effect == "counter":
            spec = COUNTER_EFFECTS.get(informant.id)
            if spec is None or not spec.mult_factor_per:
                continue
            count = int(counts.get(informant.id, 0))
            if count <= 0:
                continue
            # Growth informants own fractional Integrity values (for example
            # 好事之徒 at count 1 gives a ×1.1 factor).  Integrity stays
            # fractional through the multiplication; only the final
            # chips × Integrity result is floored.
            factor = 1 + spec.mult_factor_per * count
            mult *= factor
            steps.append(
                f"{informant.name}(计数{count})"
                f"可信度×{_fmt_number(factor)}"
            )
    for informant in context.informants:
        trait = context.informant_traits.get(informant.id)
        if trait is None or trait.effect != "multiplier":
            continue
        mult *= trait.value
        steps.append(
            f"{informant.name}({trait.name})"
            f"可信度×{_fmt_number(trait.value)}"
        )
    extra_multiplier = context.extra_multiplier or 1
    mult *= extra_multiplier
    if extra_multiplier != 1:
        steps.append(f"额外可信度×{_fmt_number(extra_multiplier)}")
    unscored = len(cards) - len(shape.act)
    if unscored:
        steps.append(f"未计分牌{unscored}张")

    score = math.floor(chips * mult + 1e-9)
    steps.append(
        f"结果:传闻{_fmt_number(chips)}×可信度{_fmt_number(mult)}={score}"
    )
    return chips, mult, score, " ; ".join(steps), attributes


def evaluate_play(
    cards: Sequence[Card],
    levels: Mapping[HandType, int] | None = None,
    context: ScoringContext | None = None,
) -> PlayEvaluation:
    """Evaluate one selected play (1..5 cards).

    Passing only ``levels`` keeps the original base-game behaviour.  Pass a
    :class:`ScoringContext` to apply informant rules, informant effects, extra
    values and the remaining play/discard counts.  The returned
    ``scoring_positions`` are in selection order; the calculation itself keeps
    the reference calculator's internal scoring order.
    """
    if not 1 <= len(cards) <= 5:
        raise ValueError("a play must contain between 1 and 5 cards")

    ctx = context or ScoringContext()
    if levels is not None:
        ctx = replace(ctx, levels=dict(levels))

    rules = _rules(ctx)
    shape = _classify(cards, rules)
    lucky = [
        informant for informant in ctx.informants
        if informant.effect == "lucky"
    ]
    if lucky:
        probability = min(1.0, max(0.0, float(lucky[0].value or 0)))
        (
            base_chips,
            base_mult,
            base_score,
            base_formula,
            attributes,
        ) = _score(cards, shape, rules, ctx)
        (
            boost_chips,
            boost_mult,
            boost_score,
            boost_formula,
            _,
        ) = _score(
            cards,
            shape,
            rules,
            ctx,
            bonus_levels={shape.hand_type: 1},
        )
        chips = (1 - probability) * base_chips + probability * boost_chips
        mult = (1 - probability) * base_mult + probability * boost_mult
        expected_score = (
            (1 - probability) * base_score + probability * boost_score
        )
        score = math.floor(expected_score + 1e-9)
        formula = (
            f"幸运之冠({_fmt_number(probability * 100)}%概率牌型等级+1,"
            f"期望): 未提升[{base_formula}] ; 提升1级[{boost_formula}] ; "
            f"期望分={_fmt_number(expected_score)}→{score}"
        )
    else:
        chips, mult, score, formula, attributes = _score(
            cards, shape, rules, ctx
        )
    return PlayEvaluation(
        hand_type=shape.hand_type,
        scoring_positions=tuple(sorted(shape.act)),
        chips=chips,
        mult=mult,
        score=score,
        formula=formula,
        attributes=attributes,
    )
