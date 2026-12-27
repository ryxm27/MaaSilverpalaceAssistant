import unittest

from agent.gambit.hand_eval import HandType, ScoringContext, evaluate_play
from agent.gambit.informants import (
    INFORMANTS,
    REFERENCE_INFORMANTS,
    resolve_informants,
)
from agent.gambit.models import Card, GameHud, Suit
from agent.gambit.planner import ActionKind, choose_action

SUIT_BY_LETTER = {
    "S": Suit.SNOWFLAKE,
    "F": Suit.FEATHER,
    "R": Suit.ROSE,
    "M": Suit.MOON,
}
RANK_BY_LABEL = {
    **{str(rank): rank for rank in range(2, 11)},
    "J": 11,
    "Q": 12,
    "K": 13,
    "A": 14,
}


def hand(*labels: str) -> list[Card]:
    cards = []
    for label in labels:
        cards.append(
            Card(RANK_BY_LABEL[label[:-1]], SUIT_BY_LETTER[label[-1]])
        )
    return cards


def context(*, informants=(), **kwargs) -> ScoringContext:
    return ScoringContext(informants=tuple(informants), **kwargs)


class InformantCatalogTests(unittest.TestCase):
    def test_catalog_matches_reference_modeled_informants(self) -> None:
        self.assertEqual(len(REFERENCE_INFORMANTS), 39)
        self.assertEqual(len(INFORMANTS), 70)
        self.assertEqual(
            {informant.id for informant in INFORMANTS},
            set(range(1, 73)) - {37, 39},
        )
        self.assertEqual(len({informant.name for informant in INFORMANTS}), 70)

    def test_resolve_by_id_name_and_k_prefix(self) -> None:
        for ref in (19, "19", "k19", "亲与爱"):
            self.assertEqual(resolve_informants([ref])[0].name, "亲与爱")

    def test_unknown_informant_is_rejected(self) -> None:
        with self.assertRaises(KeyError):
            resolve_informants(["不存在的知情者"])
        with self.assertRaises(KeyError):
            resolve_informants([999])

    def test_resolution_uses_reference_order_and_deduplicates(self) -> None:
        resolved = resolve_informants(["同乐之冠", "宽容", 19, "宽容"])
        self.assertEqual(
            [informant.name for informant in resolved],
            ["宽容", "同乐之冠", "亲与爱"],
        )


class InformantRuleTests(unittest.TestCase):
    def test_leniency_allows_four_card_flush(self) -> None:
        cards = hand("2S", "5S", "9S", "KS")
        base = evaluate_play(cards)
        result = evaluate_play(cards, context=context(informants=["宽容"]))
        self.assertEqual(base.hand_type, HandType.HIGH_CARD)
        self.assertEqual(result.hand_type, HandType.FLUSH)
        self.assertEqual(result.score, (50 + 2 + 5 + 9 + 10) * 6)
        self.assertEqual(result.scoring_positions, (0, 1, 2, 3))

    def test_leniency_ignores_kicker_outside_the_four_card_flush(self) -> None:
        cards = hand("2S", "5S", "9S", "KS", "KM")
        result = evaluate_play(cards, context=context(informants=["宽容"]))
        self.assertEqual(result.hand_type, HandType.FLUSH)
        self.assertEqual(result.scoring_positions, (0, 1, 2, 3))
        self.assertEqual(result.score, (50 + 2 + 5 + 9 + 10) * 6)

    def test_leniency_allows_four_card_straight(self) -> None:
        cards = hand("5S", "6M", "7R", "8M")
        base = evaluate_play(cards)
        result = evaluate_play(cards, context=context(informants=["宽容"]))
        self.assertEqual(base.hand_type, HandType.HIGH_CARD)
        self.assertEqual(result.hand_type, HandType.STRAIGHT)
        self.assertEqual(result.score, (40 + 5 + 6 + 7 + 8) * 4)

    def test_leap_allows_gapped_straight(self) -> None:
        cards = hand("2S", "4M", "6R", "8M", "10S")
        base = evaluate_play(cards)
        result = evaluate_play(cards, context=context(informants=["跳跃"]))
        self.assertEqual(base.hand_type, HandType.HIGH_CARD)
        self.assertEqual(result.hand_type, HandType.STRAIGHT)
        self.assertEqual(result.score, (40 + 2 + 4 + 6 + 8 + 10) * 4)

    def test_alliance_merges_snowflake_with_feather(self) -> None:
        cards = hand("2S", "4F", "6S", "8F", "10S")
        base = evaluate_play(cards)
        result = evaluate_play(cards, context=context(informants=["同盟"]))
        self.assertEqual(base.hand_type, HandType.HIGH_CARD)
        self.assertEqual(result.hand_type, HandType.FLUSH)
        self.assertEqual(result.score, (50 + 2 + 4 + 6 + 8 + 10) * 6)

    def test_alliance_merges_rose_with_moon(self) -> None:
        cards = hand("2R", "4M", "6R", "8M", "10R")
        result = evaluate_play(cards, context=context(informants=["同盟"]))
        self.assertEqual(result.hand_type, HandType.FLUSH)

    def test_radiation_scores_every_played_card(self) -> None:
        cards = hand("AS", "KM", "9R", "5F", "2S")
        base = evaluate_play(cards)
        result = evaluate_play(cards, context=context(informants=["辐射"]))
        self.assertEqual(base.hand_type, HandType.HIGH_CARD)
        self.assertEqual(result.hand_type, HandType.HIGH_CARD)
        self.assertEqual(base.score, 10 + 11)
        self.assertEqual(result.score, 10 + 11 + 10 + 9 + 5 + 2)
        self.assertEqual(result.scoring_positions, (0, 1, 2, 3, 4))

    def test_ensemble_treats_every_card_as_a_person(self) -> None:
        cards = hand("AS", "2M", "4R", "6F", "9S")
        without_ensemble = evaluate_play(
            cards, context=context(informants=["首秀", "安可"])
        )
        with_ensemble = evaluate_play(
            cards, context=context(informants=["群像", "首秀", "安可"])
        )
        self.assertEqual(without_ensemble.hand_type, HandType.HIGH_CARD)
        # A is not a person without 群像, so 首秀/安可 do not trigger.
        self.assertEqual(without_ensemble.score, 10 + 11)
        # With 群像 the A is a person: 安可 doubles its chip and 首秀.
        self.assertEqual(with_ensemble.chips, 10 + 11 * 2)
        self.assertEqual(with_ensemble.mult, 1 + 6 * 2)
        self.assertEqual(with_ensemble.score, 416)

    def test_intersection_and_other_rule_informants_stack(self) -> None:
        cards = hand("2S", "4S", "6S", "8F", "10S")
        result = evaluate_play(
            cards,
            context=context(informants=["宽容", "同盟", "亲与爱"]),
        )
        self.assertEqual(result.hand_type, HandType.FLUSH)
        self.assertEqual(result.chips, 50 + 2 + 4 + 6 + 8 + 10)
        self.assertEqual(result.mult, 6 * 2)


class InformantEffectTests(unittest.TestCase):
    def test_flush_additions_then_conditional_multiplier(self) -> None:
        cards = hand("AS", "KS", "9S", "6S", "4S")
        plain = evaluate_play(cards)
        result = evaluate_play(
            cards,
            context=context(
                informants=["同乐之冠", "血亲之冠", "亲与爱"],
                extra_chips=10,
                extra_mult=4,
                extra_multiplier=1.5,
            ),
        )
        self.assertEqual(plain.score, (50 + 11 + 10 + 9 + 6 + 4) * 6)
        self.assertEqual(result.chips, 50 + 11 + 10 + 9 + 6 + 4 + 60 + 10)
        self.assertEqual(result.mult, (6 + 10 + 4) * 2 * 1.5)
        self.assertEqual(result.score, int(result.chips * result.mult))

    def test_straight_multiplier(self) -> None:
        cards = hand("3S", "4M", "5R", "6F", "7S")
        result = evaluate_play(
            cards,
            context=context(informants=["顺与从"], extra_mult=2),
        )
        self.assertEqual(result.chips, 40 + 3 + 4 + 5 + 6 + 7)
        self.assertEqual(result.mult, (4 + 2) * 3)
        self.assertEqual(result.score, 65 * 18)

    def test_coronation_doubles_multiplier_for_each_q_and_k(self) -> None:
        cards = hand("QS", "QM")
        plain = evaluate_play(cards)
        result = evaluate_play(cards, context=context(informants=["加冕"]))
        self.assertEqual(plain.score, (30 + 10 + 10) * 2)
        self.assertEqual(result.chips, 30 + 10 + 10)
        self.assertEqual(result.mult, 2 * 2 * 2)
        self.assertEqual(result.score, 50 * 8)

    def test_coronation_multiplier_runs_after_card_mult_additions(self) -> None:
        cards = hand("QS", "QM")
        result = evaluate_play(
            cards, context=context(informants=["加冕", "首秀"])
        )
        # Q1: +10 chips, +6 mult, x2; Q2: +10 chips, +6 mult, x2.
        self.assertEqual(result.chips, 50)
        self.assertEqual(result.mult, ((2 + 6) * 2 + 6) * 2)
        self.assertEqual(result.score, 50 * 44)

    def test_suit_informants_add_mult_per_scoring_card(self) -> None:
        cards = hand("2S", "4S", "6S", "8S", "10S")
        result = evaluate_play(
            cards, context=context(informants=["霜雪之冠"])
        )
        self.assertEqual(result.chips, 50 + 30)
        self.assertEqual(result.mult, 6 + 3 * 5)
        self.assertEqual(result.score, 80 * 21)

    def test_alliance_makes_both_merged_suit_informants_trigger(self) -> None:
        cards = hand("2S", "4F", "6S", "8F", "10S")
        result = evaluate_play(
            cards,
            context=context(informants=["同盟", "霜雪之冠", "长风之冠"]),
        )
        self.assertEqual(result.mult, 6 + 3 * 5 * 2)
        self.assertEqual(result.score, 80 * 36)

    def test_person_card_informants_only_count_person_cards(self) -> None:
        cards = hand("JS", "10M")
        result = evaluate_play(
            cards, context=context(informants=["上流阶层", "首秀"])
        )
        # High card J still scores J's 10 chips + 30 chips and +6 mult.
        self.assertEqual(result.chips, 10 + 10 + 30)
        self.assertEqual(result.mult, 1 + 6)
        self.assertEqual(result.score, 50 * 7)

    def test_odd_cards_trigger_twice_with_odd_supremacy_and_odd_ornament(self) -> None:
        cards = hand("AS", "3M", "5R", "7F", "9S")
        result = evaluate_play(
            cards,
            context=context(informants=["辐射", "奇数至上", "奇巧之冠"]),
        )
        expected_chips = 10 + 2 * ((11 + 31) + (3 + 31) + (5 + 31) + (7 + 31) + (9 + 31))
        self.assertEqual(result.chips, expected_chips)
        self.assertEqual(result.mult, 1)
        self.assertEqual(result.score, expected_chips)

    def test_even_cards_trigger_twice_with_even_supremacy_and_even_ornament(self) -> None:
        cards = hand("2S", "4M", "6R", "8F", "10S")
        result = evaluate_play(
            cards,
            context=context(informants=["偶数至上", "偶合之冠"]),
        )
        # Without 辐射 only the highest card (10) scores, but it is even:
        # its chip and +4 可信度 trigger twice.
        self.assertEqual(result.chips, 10 + 2 * 10)
        self.assertEqual(result.mult, 1 + 2 * 4)

    def test_pair_informants_add_chips_and_mult(self) -> None:
        cards = hand("4S", "4M")
        result = evaluate_play(
            cards, context=context(informants=["孪生之冠", "双子之冠"])
        )
        self.assertEqual(result.chips, 30 + 4 + 4 + 50)
        self.assertEqual(result.mult, 2 + 8)
        self.assertEqual(result.score, 88 * 10)

    def test_ensemble_requires_three_matching_suits(self) -> None:
        cards = hand("2S", "3S", "4S", "5M", "6R")
        result = evaluate_play(cards, context=context(informants=["笼络"]))
        self.assertEqual(result.hand_type, HandType.STRAIGHT)
        self.assertEqual(result.chips, 40 + 2 + 3 + 4 + 5 + 6 + 50)
        self.assertEqual(result.score, 60 * 4 + 50 * 4)

    def test_saturation_counts_only_five_scoring_cards(self) -> None:
        cards = hand("2S", "4S", "6S", "8S", "10S")
        full = evaluate_play(cards, context=context(informants=["饱和集"]))
        short = evaluate_play(
            hand("2S", "4S", "6S", "8S"),
            context=context(informants=["饱和集", "宽容"]),
        )
        self.assertEqual(full.mult, 6 + 4)
        self.assertEqual(short.mult, 6)  # 4-card flush does not trigger five.

    def test_discard_pile_informants_use_remaining_discards(self) -> None:
        cards = hand("4S", "4M")
        thrift = evaluate_play(
            cards,
            context=context(informants=["节俭"], discards_left=3),
        )
        self.assertEqual(thrift.chips, 38 + 25 * 3)
        self.assertEqual(thrift.score, (38 + 75) * 2)

        dead_end = evaluate_play(
            cards,
            context=context(informants=["穷途之冠"], discards_left=2),
        )
        self.assertEqual(dead_end.mult, 2 + 15)
        no_bonus = evaluate_play(
            cards,
            context=context(informants=["穷途之冠"], discards_left=1),
        )
        self.assertEqual(no_bonus.mult, 2)

    def test_last_battle_only_applies_on_last_play(self) -> None:
        cards = hand("4S", "4M")
        last = evaluate_play(
            cards,
            context=context(informants=["最后一战"], plays_left=1),
        )
        self.assertEqual(last.mult, 2 * 3)
        self.assertEqual(last.score, 38 * 6)
        earlier = evaluate_play(
            cards,
            context=context(informants=["最后一战"], plays_left=2),
        )
        self.assertEqual(earlier.score, 38 * 2)

    def test_unscored_and_distinct_rank_informants(self) -> None:
        # A pair with two kickers: two cards do not score.
        cards = hand("4S", "4M", "7R", "9F")
        result = evaluate_play(
            cards, context=context(informants=["稳定结构", "弃子之冠"])
        )
        self.assertEqual(result.chips, 38 + 20 * 2)
        self.assertEqual(result.mult, 2 + 10)
        self.assertEqual(result.score, 78 * 12)

        # A straight has 5 distinct scoring ranks, so 互斥集 applies.
        straight = hand("2S", "3S", "4S", "5M", "6R")
        distinct = evaluate_play(
            straight, context=context(informants=["互斥集"])
        )
        self.assertEqual(distinct.chips, 60 + 60)
        self.assertEqual(distinct.score, 120 * 4)

        # Two pair has only 2 distinct ranks among 4 scoring cards.
        two_pair = hand("4S", "4M", "7R", "7F")
        not_distinct = evaluate_play(
            two_pair, context=context(informants=["互斥集"])
        )
        self.assertEqual(not_distinct.score, (40 + 8 + 14) * 2)

    def test_duo_counts_only_two_scoring_cards(self) -> None:
        cards = hand("4S", "4M")
        result = evaluate_play(
            cards, context=context(informants=["二进之冠"])
        )
        self.assertEqual(result.chips, 38)
        self.assertEqual(result.mult, 2 + 15)
        self.assertEqual(result.score, 38 * 17)

    def test_public_trust_uses_sum_of_all_hand_levels(self) -> None:
        cards = hand("4S", "4M")
        levels = {HandType.ONE_PAIR: 3, HandType.FLUSH: 2}
        # Base sum = 1*9, plus +2 for pair level 3 and +1 for flush level 2.
        result = evaluate_play(
            cards,
            context=context(
                informants=["公信之冠"], levels=levels
            ),
        )
        self.assertEqual(result.chips, 30 + 15 * 2 + 4 + 4)
        self.assertEqual(result.mult, 2 + 2 * 2 + 2 * 12)
        self.assertEqual(result.score, 68 * 30)

    def test_extra_values_and_floor(self) -> None:
        cards = hand("2S")
        result = evaluate_play(
            cards,
            context=context(
                extra_chips=3, extra_mult=2, extra_multiplier=1.5
            ),
        )
        self.assertEqual(result.chips, 15)
        self.assertEqual(result.mult, 4.5)
        self.assertEqual(result.score, 67)
        # The reference treats a zero multiplier as 1 ("num('x') || 1").
        zero_multiplier = evaluate_play(
            cards, context=context(extra_multiplier=0)
        )
        self.assertEqual(zero_multiplier.score, 12)

    def test_level_is_applied_to_hand_base(self) -> None:
        cards = hand("AS", "KS", "9S", "6S", "4S")
        result = evaluate_play(
            cards,
            context=ScoringContext(
                levels={HandType.FLUSH: 2},
                informants=("同乐之冠",),
            ),
        )
        # Flush Lv2: (50+15) + (6+3) = 65 chips, 9 mult base, +10 from 同乐.
        self.assertEqual(result.chips, 65 + 11 + 10 + 9 + 6 + 4)
        self.assertEqual(result.mult, 9 + 10)

    def test_formula_lists_base_cards_informants_extras_and_result(self) -> None:
        cards = hand("AS", "KS", "9S", "6S", "4S")
        result = evaluate_play(
            cards,
            context=context(
                informants=["同乐之冠", "血亲之冠", "亲与爱"],
                extra_chips=10,
                extra_mult=4,
                extra_multiplier=1.5,
            ),
        )
        formula = result.formula
        self.assertIn("基础:同族Lv1(50传闻/6可信度)", formula)
        self.assertIn("AS 传闻+11", formula)
        self.assertIn("KS 传闻+10", formula)
        self.assertIn("血亲之冠(flush)传闻+60", formula)
        self.assertIn("同乐之冠(flush)可信度+10", formula)
        self.assertIn("额外传闻+10", formula)
        self.assertIn("额外可信度+4", formula)
        self.assertIn("亲与爱(flush)可信度×2", formula)
        self.assertIn("额外可信度×1.5", formula)
        self.assertTrue(
            formula.endswith("结果:传闻160×可信度60=9600")
        )

    def test_formula_records_rule_and_repeated_triggers(self) -> None:
        flush = evaluate_play(
            hand("2S", "5S", "9S", "KS"),
            context=context(informants=["宽容"]),
        )
        self.assertIn("改牌型:宽容", flush.formula)
        self.assertTrue(
            flush.formula.endswith("结果:传闻76×可信度6=456")
        )

        repeated = evaluate_play(
            hand("10S", "4M", "6R", "7F", "9M"),
            context=context(informants=["偶数至上", "偶合之冠"]),
        )
        self.assertIn("额外触发:10S因偶数至上共触发2次", repeated.formula)
        self.assertIn("10S#1 传闻+10", repeated.formula)
        self.assertIn("10S#2 传闻+10", repeated.formula)
        self.assertIn("偶合之冠可信度+4", repeated.formula)
        self.assertTrue(
            repeated.formula.endswith("结果:传闻30×可信度9=270")
        )


def make_hud(
    *,
    current_score: int = 0,
    target_score: int = 120,
    plays_left: int = 4,
    discards_left: int = 4,
) -> GameHud:
    return GameHud(
        round_index=1,
        round_total=6,
        current_score=current_score,
        target_score=target_score,
        plays_left=plays_left,
        discards_left=discards_left,
        insider_info=15,
        informants=0,
        informant_cap=5,
        seals=0,
        seal_cap=2,
        hand_count=8,
        deck_count=44,
    )


class InformantPlannerTests(unittest.TestCase):
    def test_leniency_changes_best_play_choice(self) -> None:
        cards = hand("2S", "5S", "9S", "KS", "3M", "6M", "8R", "10F")
        hud = make_hud(target_score=1000)
        without = choose_action(hud, cards)
        with_leniency = choose_action(
            hud, cards, context=context(informants=["宽容"])
        )
        self.assertEqual(without.kind, ActionKind.DISCARD)
        self.assertEqual(with_leniency.kind, ActionKind.PLAY)
        self.assertEqual(with_leniency.evaluation.hand_type, HandType.FLUSH)
        self.assertEqual(with_leniency.card_indices, (0, 1, 2, 3))
        self.assertEqual(with_leniency.evaluation.score, 456)

    def test_last_battle_uses_remaining_plays_from_hud(self) -> None:
        cards = hand("4S", "4M", "7R", "9F", "2S", "3M", "6F", "8R")
        hud = make_hud(target_score=200, plays_left=1)
        without = choose_action(hud, cards)
        with_buff = choose_action(
            hud, cards, context=context(informants=["最后一战"])
        )
        self.assertEqual(without.kind, ActionKind.DISCARD)
        self.assertEqual(with_buff.kind, ActionKind.PLAY)
        self.assertEqual(with_buff.evaluation.score, 38 * 6)
        self.assertEqual(with_buff.card_indices, (0, 1))

    def test_thrift_uses_remaining_discards_from_hud(self) -> None:
        cards = hand("4S", "4M", "7R", "9F", "2S", "3M", "6F", "8R")
        ctx = context(informants=["节俭"])
        rich = choose_action(
            make_hud(target_score=1000, discards_left=4), cards, context=ctx
        )
        poor = choose_action(
            make_hud(target_score=1000, discards_left=1), cards, context=ctx
        )
        self.assertEqual(rich.kind, ActionKind.PLAY)
        self.assertEqual(rich.evaluation.chips, 38 + 25 * 4)
        self.assertEqual(poor.kind, ActionKind.DISCARD)


if __name__ == "__main__":
    unittest.main()
