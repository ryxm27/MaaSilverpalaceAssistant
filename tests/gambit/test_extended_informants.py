import math
import unittest

from agent.gambit.hand_eval import HandType, ScoringContext, evaluate_play
from agent.gambit.models import Card, GameHud, Suit
from agent.gambit.run_state import RunScoringState
from agent.gambit.shop import ShopItem, ShopItemKind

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
    return [
        Card(RANK_BY_LABEL[label[:-1]], SUIT_BY_LETTER[label[-1]])
        for label in labels
    ]


def context(*, informants=(), **kwargs) -> ScoringContext:
    return ScoringContext(informants=tuple(informants), **kwargs)


def make_hud(
    *,
    round_index: int = 1,
    round_total: int = 6,
    current_score: int = 0,
    target_score: int = 120,
    plays_left: int = 4,
    discards_left: int = 4,
) -> GameHud:
    return GameHud(
        round_index=round_index,
        round_total=round_total,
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


def buy(state: RunScoringState, name: str, kind: ShopItemKind = ShopItemKind.INFORMANT) -> None:
    state.record_purchase(
        ShopItem(
            index=0,
            name=name,
            description="",
            rarity="普通" if kind is ShopItemKind.INFORMANT else "",
            kind=kind,
            price=4,
            available=True,
        )
    )


class ExtendedStaticInformantTests(unittest.TestCase):
    def test_solitary_crown_adds_mult_per_unscored_card(self) -> None:
        cards = hand("4S", "4M", "7R", "9F", "2S")
        result = evaluate_play(cards, context=context(informants=["孤行之冠"]))
        self.assertEqual(result.chips, 38)
        self.assertEqual(result.mult, 2 + 4 * 3)
        self.assertEqual(result.score, 38 * 14)

    def test_higher_education_adds_chips_per_hand_level(self) -> None:
        cards = hand("2S", "4S", "6S", "8S", "10S")
        level1 = evaluate_play(
            cards, context=context(informants=["高等教育"])
        )
        self.assertEqual(level1.chips, 50 + 30 + 15)
        self.assertEqual(level1.mult, 6)
        self.assertEqual(level1.score, 95 * 6)

        level2 = evaluate_play(
            cards,
            context=context(
                informants=["高等教育"],
                levels={HandType.FLUSH: 2},
            ),
        )
        self.assertEqual(level2.chips, 65 + 30 + 30)
        self.assertEqual(level2.mult, 9)

    def test_accomplices_adds_mult_per_owned_informant(self) -> None:
        cards = hand("4S", "4M")
        single = evaluate_play(cards, context=context(informants=["同谋"]))
        self.assertEqual(single.mult, 2 + 3 * 1)

        double = evaluate_play(
            cards,
            context=context(informants=["同谋", "双子之冠"]),
        )
        self.assertEqual(double.mult, 2 + 8 + 3 * 2)
        self.assertEqual(double.score, 38 * 16)

    def test_heir_crown_adds_chips_and_mult_per_plain_scoring_card(self) -> None:
        cards = hand("2S", "4S", "6S", "8S", "10S")
        result = evaluate_play(
            cards, context=context(informants=["储君之冠"])
        )
        self.assertEqual(result.chips, 50 + 30 + 3 * 5)
        self.assertEqual(result.mult, 6 + 2 * 5)
        self.assertEqual(result.score, 95 * 16)

    def test_favoured_crown_levels_two_pair_every_four_plays(self) -> None:
        cards = hand("4S", "4M", "7R", "7F")
        before = evaluate_play(
            cards,
            context=context(
                informants=["偏爱之冠"], informant_counts={52: 3}
            ),
        )
        self.assertEqual(before.score, (40 + 8 + 14) * 2)

        after = evaluate_play(
            cards,
            context=context(
                informants=["偏爱之冠"], informant_counts={52: 4}
            ),
        )
        self.assertEqual(after.chips, 60 + 8 + 14)
        self.assertEqual(after.mult, 4)
        self.assertEqual(after.score, 82 * 4)

    def test_lucky_crown_uses_expected_value(self) -> None:
        cards = hand("4S", "4M")
        result = evaluate_play(
            cards, context=context(informants=["幸运之冠"])
        )
        # 75% at Lv1 (38*2=76), 25% at Lv2 (53*4=212).
        self.assertEqual(result.score, math.floor(0.75 * 76 + 0.25 * 212))
        self.assertIn("幸运之冠(25%", result.formula)

    def test_seal_grant_and_meta_informants_do_not_change_score(self) -> None:
        cards = hand("AS")
        plain = evaluate_play(cards)
        seal = evaluate_play(
            cards, context=context(informants=["独角之冠"])
        )
        self.assertEqual(seal.score, plain.score)

        meta_names = [
            "交易",
            "职业酒客",
            "守财奴",
            "初衷之冠",
            "白银生长",
            "平民史观",
            "特权",
            "挑剔",
            "衔尾之冠",
        ]
        meta = evaluate_play(
            cards, context=context(informants=meta_names)
        )
        self.assertEqual(meta.score, plain.score)


class ExtendedGrowthTests(unittest.TestCase):
    def test_rhythm_crown_grows_with_straight_plays(self) -> None:
        cards = hand("2S", "3M", "4R", "5F", "6S")
        fresh = evaluate_play(
            cards,
            context=context(informants=["节律之冠"], informant_counts={28: 0}),
        )
        grown = evaluate_play(
            cards,
            context=context(informants=["节律之冠"], informant_counts={28: 2}),
        )
        self.assertEqual(fresh.chips, 40 + 20 + 15)
        self.assertEqual(grown.chips, 40 + 20 + 45)
        self.assertEqual(fresh.score, 75 * 4)
        self.assertEqual(grown.score, 105 * 4)

    def test_twin_shot_crown_grows_with_pair_plays(self) -> None:
        cards = hand("4S", "4M")
        fresh = evaluate_play(
            cards,
            context=context(informants=["双射之冠"], informant_counts={54: 0}),
        )
        grown = evaluate_play(
            cards,
            context=context(informants=["双射之冠"], informant_counts={54: 2}),
        )
        self.assertEqual(fresh.mult, 2 + 8)
        self.assertEqual(grown.mult, 2 + 8 * 3)
        self.assertEqual(grown.score, 38 * 26)

    def test_cajoling_grows_with_band_plays(self) -> None:
        cards = hand("2S", "3S", "4S", "5M", "6R")
        fresh = evaluate_play(
            cards, context=context(informants=["笼络"], informant_counts={61: 0})
        )
        grown = evaluate_play(
            cards, context=context(informants=["笼络"], informant_counts={61: 1})
        )
        self.assertEqual(fresh.chips, 40 + 20 + 50)
        self.assertEqual(grown.chips, 40 + 20 + 100)
        self.assertEqual(fresh.score, 110 * 4)
        self.assertEqual(grown.score, 160 * 4)

    def test_high_stability_grows_with_off2_plays(self) -> None:
        cards = hand("4S", "4M", "7R", "9F")
        fresh = evaluate_play(
            cards,
            context=context(informants=["稳定结构"], informant_counts={71: 0}),
        )
        grown = evaluate_play(
            cards,
            context=context(informants=["稳定结构"], informant_counts={71: 1}),
        )
        self.assertEqual(fresh.mult, 2 + 10)
        self.assertEqual(grown.mult, 2 + 10 * 2)
        self.assertEqual(grown.score, 38 * 22)

    def test_accumulated_growth_applies_to_every_hand_type(self) -> None:
        pair = hand("4S", "4M")
        straight = hand("2S", "3S", "4S", "5M", "6R")

        rhythm = evaluate_play(
            pair,
            context=context(informants=["节律之冠"], informant_counts={28: 2}),
        )
        self.assertEqual(rhythm.chips, 38 + 15 * 2)
        self.assertEqual(rhythm.mult, 2)
        self.assertIn("节律之冠(累计2)传闻+30", rhythm.formula)

        twin_shot = evaluate_play(
            straight,
            context=context(informants=["双射之冠"], informant_counts={54: 1}),
        )
        self.assertEqual(twin_shot.mult, 4 + 8)
        self.assertIn("双射之冠(累计1)可信度+8", twin_shot.formula)

        cajoling = evaluate_play(
            pair,
            context=context(informants=["笼络"], informant_counts={61: 1}),
        )
        self.assertEqual(cajoling.chips, 38 + 50)
        self.assertIn("笼络(累计1)传闻+50", cajoling.formula)

        stable = evaluate_play(
            pair,
            context=context(informants=["稳定结构"], informant_counts={71: 2}),
        )
        self.assertEqual(stable.mult, 2 + 10 * 2)
        self.assertIn("稳定结构(累计2)可信度+20", stable.formula)

    def test_solitary_crown_accumulates_across_plays(self) -> None:
        pair = hand("4S", "4M")
        carried = evaluate_play(
            pair,
            context=context(informants=["孤行之冠"], informant_counts={56: 2}),
        )
        self.assertEqual(carried.mult, 2 + 4 * 2)
        self.assertIn("孤行之冠(累计2)可信度+8", carried.formula)

        # Current play has two more unscored cards: 2 prior + 2 current stacks.
        with_kickers = hand("4S", "4M", "7R", "9F")
        triggering = evaluate_play(
            with_kickers,
            context=context(informants=["孤行之冠"], informant_counts={56: 2}),
        )
        self.assertEqual(triggering.mult, 2 + 4 * 4)
        self.assertIn("孤行之冠(累计4)可信度+16", triggering.formula)


class ExtendedCounterTests(unittest.TestCase):
    def test_counter_effects_apply_chips_mult_and_factors(self) -> None:
        cards = hand("4S", "4M")
        # id -> (chips, mult, score) with counter=2 on a pair (base 38, 2).
        expected = {
            23: (38, 3.2, 121),
            58: (78, 2.4, 187),
            66: (38, 3.2, 121),
            69: (38, 3.2, 121),
            38: (38, 2.8, 106),
            44: (38, 2.6, 98),
            47: (38, 2.4, 91),
            16: (38, 2.4, 91),
            22: (48, 2, 96),
            65: (78, 2, 156),
            67: (38, 22, 836),
            68: (38, 2.8, 106),
            55: (38, 2.4, 91),
        }
        for informant_id, (chips, mult, score) in expected.items():
            with self.subTest(informant_id=informant_id):
                result = evaluate_play(
                    cards,
                    context=ScoringContext(
                        informants=(informant_id,),
                        informant_counts={informant_id: 2},
                    ),
                )
                self.assertAlmostEqual(result.chips, chips)
                self.assertAlmostEqual(result.mult, mult)
                self.assertEqual(result.score, score)

    def test_fractional_integrity_is_kept_before_final_floor(self) -> None:
        cards = hand("4S", "4M")
        # Count 1: 2.0 × 1.3 = 2.6; 38 × 2.6 = 98.8 -> 98.
        austerity = evaluate_play(
            cards,
            context=ScoringContext(
                informants=(23,),
                informant_counts={23: 1},
            ),
        )
        self.assertAlmostEqual(austerity.mult, 2.6)
        self.assertEqual(austerity.score, 98)

        # Count 1: +20 chips and ×1.1 Integrity; 58 × 2.2 = 127.6 -> 127.
        friend = evaluate_play(
            cards,
            context=ScoringContext(
                informants=(58,),
                informant_counts={58: 1},
            ),
        )
        self.assertAlmostEqual(friend.chips, 58)
        self.assertAlmostEqual(friend.mult, 2.2)
        self.assertEqual(friend.score, 127)

        cases = {
            (23, 3): (38, 3.8, 144),
            (38, 1): (38, 2.4, 91),
            (44, 1): (38, 2.3, 87),
            (47, 1): (38, 2.2, 83),
            (16, 1): (38, 2.2, 83),
            (68, 1): (38, 2.4, 91),
            (55, 1): (38, 2.2, 83),
            (23, 4): (38, 4.4, 167),
            (58, 10): (238, 4, 952),
            (66, 4): (38, 4.4, 167),
            (69, 4): (38, 4.4, 167),
        }
        for (informant_id, count), (chips, mult, score) in cases.items():
            with self.subTest(informant_id=informant_id, count=count):
                result = evaluate_play(
                    cards,
                    context=ScoringContext(
                        informants=(informant_id,),
                        informant_counts={informant_id: count},
                    ),
                )
                self.assertAlmostEqual(result.chips, chips)
                self.assertAlmostEqual(result.mult, mult)
                self.assertEqual(result.score, score)

    def test_growth_counters_do_not_apply_without_the_informant(self) -> None:
        cards = hand("4S", "4M")
        result = evaluate_play(
            cards,
            context=ScoringContext(informant_counts={28: 5, 54: 5, 23: 5}),
        )
        self.assertEqual(result.score, 76)


class RunStateEventTests(unittest.TestCase):
    def test_play_events_update_growth_counters(self) -> None:
        state = RunScoringState()
        for name in (
            "双射之冠",
            "节律之冠",
            "笼络",
            "稳定结构",
            "偏爱之冠",
            "孤行之冠",
        ):
            buy(state, name)
        for cards in (
            hand("4S", "4M"),
            hand("4S", "4M", "7R", "7F"),
            hand("2S", "3S", "4S", "5M", "6R"),
            hand("4S", "4M", "7R", "9F"),
        ):
            evaluation = evaluate_play(
                cards, context=state.scoring_context()
            )
            state.record_play(evaluation)
        self.assertEqual(state.counters.get(54), 3)
        self.assertEqual(state.counters.get(28), 1)
        self.assertEqual(state.counters.get(61), 1)
        self.assertEqual(state.counters.get(71), 1)
        self.assertEqual(state.counters.get(52), 1)
        self.assertEqual(state.counters.get(56), 2)

    def test_growth_bonuses_apply_to_other_hands_after_playing(self) -> None:
        state = RunScoringState()
        for name in ("节律之冠", "双射之冠", "笼络", "稳定结构", "孤行之冠"):
            buy(state, name)
        straight = hand("2S", "3S", "4S", "5M", "6R")
        state.record_play(
            evaluate_play(straight, context=state.scoring_context())
        )
        pair_with_kickers = hand("4S", "4M", "7R", "9F")
        state.record_play(
            evaluate_play(pair_with_kickers, context=state.scoring_context())
        )
        self.assertEqual(state.counters.get(28), 1)
        self.assertEqual(state.counters.get(54), 1)
        self.assertEqual(state.counters.get(56), 2)
        self.assertEqual(state.counters.get(61), 1)
        self.assertEqual(state.counters.get(71), 1)

        # A plain flush triggers none of those conditions, but still receives
        # every previously accumulated growth stack.
        result = evaluate_play(
            hand("2S", "4S", "6S", "8S", "10S"),
            context=state.scoring_context(),
        )
        self.assertEqual(result.chips, 80 + 15 + 50)
        self.assertAlmostEqual(result.mult, 6 + 8 + 8 + 10)
        self.assertEqual(result.score, 145 * 32)

    def test_discard_reroll_and_round_end_events(self) -> None:
        state = RunScoringState()
        for name in ("背叛者", "好事之徒", "苦修", "两面派"):
            buy(state, name)
        hud = make_hud(round_index=1, discards_left=4, plays_left=4)
        state.sync_hud(hud)
        pair = evaluate_play(hand("4S", "4M"), context=state.scoring_context())
        state.record_play(pair)

        state.record_discard(hand("JS", "QM", "3F"))
        state.record_reroll()
        state.record_reroll()
        state.record_round_end()
        state.record_round_end()  # idempotent within the same round

        self.assertEqual(state.counters.get(22), 2)
        self.assertEqual(state.counters.get(58), 2)
        self.assertEqual(state.counters.get(23), 1)
        self.assertEqual(state.counters.get(55), 1)

        # A new round finalizes the previous round only once; no Chaos-Insignia
        # card is generated or tracked.
        state.sync_hud(make_hud(round_index=2, discards_left=2, plays_left=4))
        self.assertEqual(state.counters.get(23), 1)
        self.assertEqual(state.counters.get(55), 1)
        self.assertNotIn(37, state.counters)
        self.assertNotIn(39, state.counters)

    def test_event_counters_are_run_level_before_purchase(self) -> None:
        state = RunScoringState()
        state.sync_hud(make_hud(round_index=1, discards_left=4, plays_left=4))
        pair = evaluate_play(hand("4S", "4M"), context=state.scoring_context())
        state.record_play(pair)
        state.record_discard(hand("JS", "QM", "3F"))
        state.record_reroll()
        state.record_round_end()
        self.assertEqual(state.counters.get(54), 1)
        self.assertEqual(state.counters.get(52, 0), 0)
        self.assertEqual(state.counters.get(22), 2)
        self.assertEqual(state.counters.get(58), 1)
        self.assertEqual(state.counters.get(23), 1)
        self.assertEqual(state.counters.get(55), 1)

        buy(state, "苦修")
        buy(state, "背叛者")
        buy(state, "好事之徒")
        buy(state, "两面派")
        context = state.scoring_context()
        self.assertEqual(context.informant_counts.get(23), 1)
        self.assertEqual(context.informant_counts.get(22), 2)
        self.assertEqual(context.informant_counts.get(58), 1)
        self.assertEqual(context.informant_counts.get(55), 1)

    def test_log_regression_good_deed_counter_pre_purchase(self) -> None:
        # 2026-12-26 log: 好事之徒 was bought in round 3 after the run's only
        # round-1 reroll.  Later plays still counted that reroll: +20 chips
        # and a fractional ×1.1 Integrity (final product floors).
        state = RunScoringState()
        state.record_reroll()  # happens before 好事之徒 is owned
        for name in ("奇巧之冠", "金月之冠", "顺与从", "安可", "好事之徒"):
            buy(state, name)
        state.levels[HandType.TWO_PAIR] = 2
        state.levels[HandType.STRAIGHT] = 2

        pair_k = evaluate_play(
            hand("KM", "KR"), context=state.scoring_context()
        )
        self.assertIn("好事之徒(计数1)可信度×1.1", pair_k.formula)
        self.assertAlmostEqual(pair_k.chips, 90)
        self.assertAlmostEqual(pair_k.mult, 8.8)
        self.assertEqual(pair_k.score, 792)

        double_seven = evaluate_play(
            hand("8M", "8R", "7M", "7S"), context=state.scoring_context()
        )
        self.assertIn("好事之徒(计数1)可信度×1.1", double_seven.formula)
        self.assertAlmostEqual(double_seven.chips, 172)
        self.assertAlmostEqual(double_seven.mult, 11)
        self.assertEqual(double_seven.score, 1892)

    def test_round_end_requires_three_discards_and_one_play(self) -> None:
        state = RunScoringState()
        buy(state, "苦修")
        buy(state, "两面派")
        state.sync_hud(make_hud(round_index=1, discards_left=2, plays_left=4))
        pair = evaluate_play(hand("4S", "4M"), context=state.scoring_context())
        state.record_play(pair)
        state.record_play(pair)
        state.record_round_end()
        self.assertNotIn(23, state.counters)
        self.assertNotIn(55, state.counters)

    def test_favoured_crown_play_counter_reaches_next_level(self) -> None:
        state = RunScoringState()
        buy(state, "偏爱之冠")
        two_pair = hand("4S", "4M", "7R", "7F")
        for _ in range(4):
            evaluation = evaluate_play(
                two_pair, context=state.scoring_context()
            )
            state.record_play(evaluation)
        self.assertEqual(state.counters.get(52), 4)
        after = evaluate_play(two_pair, context=state.scoring_context())
        self.assertEqual(after.chips, 60 + 8 + 14)
        self.assertEqual(after.mult, 4)


if __name__ == "__main__":
    unittest.main()
