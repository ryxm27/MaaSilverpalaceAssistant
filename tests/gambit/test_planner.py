import unittest

from agent.gambit.models import Card, GameHud, Suit
from agent.gambit.planner import ActionKind, choose_action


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


SAMPLE_HAND = [
    Card(14, Suit.MOON),
    Card(13, Suit.MOON),
    Card(9, Suit.MOON),
    Card(8, Suit.SNOWFLAKE),
    Card(6, Suit.MOON),
    Card(5, Suit.SNOWFLAKE),
    Card(4, Suit.MOON),
    Card(3, Suit.ROSE),
]


class PlannerTests(unittest.TestCase):
    def test_play_flush_to_finish_round(self) -> None:
        decision = choose_action(make_hud(), SAMPLE_HAND)
        self.assertEqual(decision.kind, ActionKind.PLAY)
        self.assertEqual(decision.card_indices, (0, 1, 2, 4, 6))
        self.assertEqual(decision.evaluation.hand_name, "同族")
        self.assertEqual(decision.evaluation.score, 540)

    def test_play_when_current_score_already_plus_best_reaches_target(self) -> None:
        decision = choose_action(make_hud(current_score=100), SAMPLE_HAND)
        self.assertEqual(decision.kind, ActionKind.PLAY)

    def test_discard_kickers_when_hand_is_weak(self) -> None:
        hand = [
            Card(4, Suit.MOON),
            Card(4, Suit.ROSE),
            Card(14, Suit.FEATHER),
            Card(13, Suit.SNOWFLAKE),
            Card(9, Suit.MOON),
            Card(3, Suit.ROSE),
            Card(2, Suit.SNOWFLAKE),
            Card(7, Suit.FEATHER),
        ]
        decision = choose_action(make_hud(target_score=1000), hand)
        self.assertEqual(decision.kind, ActionKind.DISCARD)
        self.assertLessEqual(len(decision.card_indices), 5)
        self.assertNotIn(0, decision.card_indices)
        self.assertNotIn(1, decision.card_indices)

    def test_play_strong_hand_even_when_target_not_reached(self) -> None:
        decision = choose_action(make_hud(target_score=5000), SAMPLE_HAND)
        self.assertEqual(decision.kind, ActionKind.PLAY)
        self.assertEqual(decision.evaluation.hand_name, "同族")

    def test_no_discards_left_plays_best_hand(self) -> None:
        hand = [
            Card(4, Suit.MOON),
            Card(4, Suit.ROSE),
            Card(14, Suit.FEATHER),
            Card(13, Suit.SNOWFLAKE),
            Card(9, Suit.MOON),
        ]
        decision = choose_action(make_hud(target_score=1000, discards_left=0), hand)
        self.assertEqual(decision.kind, ActionKind.PLAY)

    def test_no_plays_left_stops(self) -> None:
        decision = choose_action(make_hud(plays_left=0), SAMPLE_HAND)
        self.assertEqual(decision.kind, ActionKind.STOP)
        self.assertEqual(decision.card_indices, ())

    def test_empty_hand_stops(self) -> None:
        decision = choose_action(make_hud(), [])
        self.assertEqual(decision.kind, ActionKind.STOP)


if __name__ == "__main__":
    unittest.main()
