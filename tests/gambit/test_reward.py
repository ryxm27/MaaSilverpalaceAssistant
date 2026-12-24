import unittest

from agent.gambit.reward import RewardMode, RewardState, choose_claim_count


def state(**overrides) -> RewardState:
    values = dict(
        success=True,
        free_time=295,
        free_time_cap=300,
        selected=4,
        max_selected=4,
        cost=20,
    )
    values.update(overrides)
    return RewardState(**values)


class RewardDecisionTests(unittest.TestCase):
    def test_one(self) -> None:
        decision = choose_claim_count(state(), RewardMode.ONE)
        self.assertEqual(decision.claim_count, 1)

    def test_max_uses_all_selected_capacity(self) -> None:
        decision = choose_claim_count(state(), RewardMode.MAX)
        self.assertEqual(decision.claim_count, 4)

    def test_max_limited_by_free_time(self) -> None:
        decision = choose_claim_count(state(free_time=12), RewardMode.MAX)
        self.assertEqual(decision.claim_count, 2)

    def test_max_screen_with_eight_rewards(self) -> None:
        decision = choose_claim_count(
            state(free_time=186, selected=8, max_selected=8, cost=40),
            RewardMode.MAX,
        )
        self.assertEqual(decision.claim_count, 8)

    def test_not_enough_free_time(self) -> None:
        decision = choose_claim_count(state(free_time=4), RewardMode.ONE)
        self.assertEqual(decision.claim_count, 0)

    def test_failed_run_never_claims(self) -> None:
        decision = choose_claim_count(state(success=False), RewardMode.ONE)
        self.assertEqual(decision.claim_count, 0)

    def test_disabled(self) -> None:
        decision = choose_claim_count(state(), RewardMode.NONE)
        self.assertEqual(decision.claim_count, 0)

    def test_missing_quantity_is_safe(self) -> None:
        decision = choose_claim_count(state(max_selected=None), RewardMode.ONE)
        self.assertEqual(decision.claim_count, 0)


if __name__ == "__main__":
    unittest.main()
