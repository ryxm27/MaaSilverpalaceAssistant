import unittest

from agent.gambit.hand_eval import (
    HandType,
    ScoringContext,
    base_values,
    evaluate_play,
)
from agent.gambit.models import Card, Suit


class BaseValueTests(unittest.TestCase):
    def test_level_growth_examples(self) -> None:
        self.assertEqual(base_values(HandType.THREE_OF_A_KIND, 2), (60, 5))
        self.assertEqual(base_values(HandType.FLUSH, 5), (110, 18))
        self.assertEqual(base_values(HandType.STRAIGHT_FLUSH, 2), (140, 15))
        self.assertEqual(base_values(HandType.HIGH_CARD, 1), (10, 1))
        self.assertEqual(base_values(HandType.TWO_PAIR, 4), (100, 8))

    def test_invalid_level(self) -> None:
        with self.assertRaises(ValueError):
            base_values(HandType.ONE_PAIR, 0)


class HandClassificationTests(unittest.TestCase):
    def test_straight_flush(self) -> None:
        cards = [
            Card(2, Suit.MOON),
            Card(3, Suit.MOON),
            Card(4, Suit.MOON),
            Card(5, Suit.MOON),
            Card(6, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.STRAIGHT_FLUSH)
        self.assertEqual(result.scoring_positions, (0, 1, 2, 3, 4))
        self.assertEqual(result.score, (100 + 2 + 3 + 4 + 5 + 6) * 10)

    def test_flush(self) -> None:
        cards = [
            Card(2, Suit.MOON),
            Card(4, Suit.MOON),
            Card(6, Suit.MOON),
            Card(8, Suit.MOON),
            Card(10, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.FLUSH)
        self.assertEqual(result.score, (50 + 30) * 6)

    def test_full_house(self) -> None:
        cards = [
            Card(5, Suit.MOON),
            Card(5, Suit.ROSE),
            Card(5, Suit.FEATHER),
            Card(8, Suit.SNOWFLAKE),
            Card(8, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.FULL_HOUSE)
        self.assertEqual(len(result.scoring_positions), 5)

    def test_four_of_a_kind_with_kicker(self) -> None:
        cards = [
            Card(7, Suit.MOON),
            Card(7, Suit.ROSE),
            Card(7, Suit.FEATHER),
            Card(7, Suit.SNOWFLAKE),
            Card(14, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.FOUR_OF_A_KIND)
        self.assertEqual(len(result.scoring_positions), 4)
        self.assertEqual(result.score, (80 + 28) * 8)

    def test_ace_low_straight(self) -> None:
        cards = [
            Card(14, Suit.MOON),
            Card(2, Suit.ROSE),
            Card(3, Suit.FEATHER),
            Card(4, Suit.SNOWFLAKE),
            Card(5, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.STRAIGHT)
        self.assertEqual(result.scoring_positions, (0, 1, 2, 3, 4))
        self.assertEqual(result.score, (40 + 11 + 2 + 3 + 4 + 5) * 4)

    def test_high_card_only_scores_highest_card(self) -> None:
        cards = [
            Card(14, Suit.MOON),
            Card(13, Suit.ROSE),
            Card(9, Suit.FEATHER),
            Card(8, Suit.SNOWFLAKE),
            Card(7, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.HIGH_CARD)
        self.assertEqual(result.scoring_positions, (0,))
        self.assertEqual(result.score, (10 + 11) * 1)

    def test_one_pair_with_kickers(self) -> None:
        cards = [
            Card(4, Suit.MOON),
            Card(4, Suit.ROSE),
            Card(14, Suit.FEATHER),
            Card(13, Suit.SNOWFLAKE),
            Card(9, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.ONE_PAIR)
        self.assertEqual(result.scoring_positions, (0, 1))
        self.assertEqual(result.score, (30 + 8) * 2)

    def test_two_pair_with_kicker(self) -> None:
        cards = [
            Card(5, Suit.MOON),
            Card(5, Suit.ROSE),
            Card(8, Suit.FEATHER),
            Card(8, Suit.SNOWFLAKE),
            Card(14, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.TWO_PAIR)
        self.assertEqual(result.scoring_positions, (0, 1, 2, 3))
        self.assertEqual(result.score, (40 + 5 + 5 + 8 + 8) * 2)

    def test_three_of_a_kind_with_kickers(self) -> None:
        cards = [
            Card(6, Suit.MOON),
            Card(6, Suit.ROSE),
            Card(6, Suit.FEATHER),
            Card(14, Suit.SNOWFLAKE),
            Card(13, Suit.MOON),
        ]
        result = evaluate_play(cards)
        self.assertEqual(result.hand_type, HandType.THREE_OF_A_KIND)
        self.assertEqual(result.scoring_positions, (0, 1, 2))
        self.assertEqual(result.score, (40 + 18) * 3)

    def test_levels_are_applied(self) -> None:
        cards = [Card(5, Suit.MOON), Card(5, Suit.ROSE)]
        result = evaluate_play(cards, {HandType.ONE_PAIR: 3})
        self.assertEqual(result.chips, 30 + 15 * 2 + 10)
        self.assertEqual(result.mult, 2 + 2 * 2)

    def test_invalid_selection_size(self) -> None:
        with self.assertRaises(ValueError):
            evaluate_play([])
        with self.assertRaises(ValueError):
            evaluate_play([Card(2, Suit.MOON)] * 6)


class ContainmentRuleTests(unittest.TestCase):
    """Containment follows the in-game hand-type table, not raw card counts."""

    @staticmethod
    def _cards(*values: tuple[int, Suit]) -> list[Card]:
        return [Card(rank, suit) for rank, suit in values]

    def test_in_game_containment_table_by_hand_type(self) -> None:
        M, R, F, S = Suit.MOON, Suit.ROSE, Suit.FEATHER, Suit.SNOWFLAKE
        cases = {
            HandType.HIGH_CARD: (0, 0, 0, 0, 0),
            HandType.ONE_PAIR: (1, 0, 0, 0, 0),
            HandType.TWO_PAIR: (1, 1, 0, 0, 0),
            HandType.THREE_OF_A_KIND: (1, 0, 1, 0, 0),
            HandType.FULL_HOUSE: (1, 1, 0, 0, 0),
            HandType.FOUR_OF_A_KIND: (1, 1, 1, 0, 0),
            HandType.STRAIGHT: (0, 0, 0, 1, 0),
            HandType.FLUSH: (0, 0, 0, 0, 1),
            HandType.STRAIGHT_FLUSH: (0, 0, 0, 1, 1),
        }
        hands = {
            HandType.HIGH_CARD: self._cards((14, M), (9, R), (8, F)),
            HandType.ONE_PAIR: self._cards((4, M), (4, R), (9, F)),
            HandType.TWO_PAIR: self._cards((5, M), (5, R), (8, F), (8, S)),
            HandType.THREE_OF_A_KIND: self._cards((6, M), (6, R), (6, F), (9, S), (13, M)),
            HandType.FULL_HOUSE: self._cards((4, M), (4, R), (4, F), (7, S), (7, M)),
            HandType.FOUR_OF_A_KIND: self._cards((4, M), (4, R), (4, F), (4, S), (7, M)),
            HandType.STRAIGHT: self._cards((2, M), (3, R), (4, F), (5, S), (6, M)),
            HandType.FLUSH: self._cards((2, M), (4, M), (6, M), (8, M), (10, M)),
            HandType.STRAIGHT_FLUSH: self._cards((2, M), (3, M), (4, M), (5, M), (6, M)),
        }
        for expected_type, (pair, two, three, line, flush) in cases.items():
            with self.subTest(hand_type=expected_type):
                result = evaluate_play(hands[expected_type])
                self.assertEqual(result.hand_type, expected_type)
                self.assertEqual(
                    (
                        result.attributes["pair"],
                        result.attributes["two"],
                        result.attributes["three"],
                        result.attributes["line"],
                        result.attributes["flush"],
                    ),
                    (pair, two, three, line, flush),
                )

    def test_full_house_triggers_two_but_not_three(self) -> None:
        cards = self._cards(
            (4, Suit.MOON),
            (4, Suit.ROSE),
            (4, Suit.FEATHER),
            (7, Suit.SNOWFLAKE),
            (7, Suit.MOON),
        )
        result = evaluate_play(
            cards,
            context=ScoringContext(
                informants=("默契之冠", "镜中之冠", "三位之冠", "众者之冠")
            ),
        )
        # Base 60x6, cards 4+4+4+7+7=26; 默契/镜中 trigger, 三位/众者 do not.
        self.assertEqual(result.chips, 60 + 26 + 60)
        self.assertEqual(result.mult, 6 + 10)
        self.assertEqual(result.score, 146 * 16)

    def test_three_of_a_kind_triggers_three_but_not_two(self) -> None:
        cards = self._cards(
            (4, Suit.MOON),
            (4, Suit.ROSE),
            (4, Suit.FEATHER),
            (7, Suit.SNOWFLAKE),
            (9, Suit.MOON),
        )
        result = evaluate_play(
            cards,
            context=ScoringContext(
                informants=("默契之冠", "镜中之冠", "三位之冠", "众者之冠")
            ),
        )
        # Base 40x3, scoring 4s only (12 chips); 三位/众者 trigger, 默契/镜中 do not.
        self.assertEqual(result.chips, 40 + 12 + 80)
        self.assertEqual(result.mult, 3 + 12)
        self.assertEqual(result.score, 132 * 15)

    def test_containment_uses_final_type_after_leniency(self) -> None:
        cards = self._cards(
            (2, Suit.SNOWFLAKE),
            (4, Suit.SNOWFLAKE),
            (6, Suit.SNOWFLAKE),
            (8, Suit.SNOWFLAKE),
            (2, Suit.ROSE),
        )
        result = evaluate_play(
            cards,
            context=ScoringContext(
                informants=("宽容", "孪生之冠", "血亲之冠", "亲与爱")
            ),
        )
        # The final type is 同族, so the raw kicker pair must not trigger 孪生.
        self.assertEqual(result.hand_type, HandType.FLUSH)
        self.assertEqual(result.attributes["pair"], 0)
        self.assertEqual(result.attributes["flush"], 1)
        self.assertEqual(result.chips, 50 + 20 + 60)
        self.assertEqual(result.mult, 6 * 2)
        self.assertEqual(result.score, 130 * 12)


if __name__ == "__main__":
    unittest.main()
