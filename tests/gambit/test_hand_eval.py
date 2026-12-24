import unittest

from agent.gambit.hand_eval import (
    HandType,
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


if __name__ == "__main__":
    unittest.main()
