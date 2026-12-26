import unittest

from agent.gambit.hand_eval import HandType, evaluate_play
from agent.gambit.models import Card, Suit
from agent.gambit.run_state import (
    RunScoringState,
    match_informant_name,
    match_lager_hand_type,
    run_state,
    run_state_for,
)
from agent.gambit.shop import ShopItem, ShopItemKind


def shop_item(
    name: str,
    kind: ShopItemKind,
    description: str = "",
) -> ShopItem:
    return ShopItem(
        index=0,
        name=name,
        description=description,
        rarity="普通" if kind is ShopItemKind.INFORMANT else "",
        kind=kind,
        price=4,
        available=True,
    )


class MatchTests(unittest.TestCase):
    def test_exact_and_noisy_informant_names(self) -> None:
        self.assertEqual(match_informant_name("宽容").id, 18)  # type: ignore[union-attr]
        self.assertEqual(match_informant_name(" 同乐之冠\n").id, 9)  # type: ignore[union-attr]
        self.assertEqual(match_informant_name("● 亲与爱").id, 19)  # type: ignore[union-attr]

    def test_extended_informant_is_matched_and_unknown_is_not_guessed(self) -> None:
        self.assertIsNotNone(match_informant_name("苦修"))
        self.assertIsNone(match_informant_name(""))
        self.assertIsNone(match_informant_name("不存在的知情者"))

    def test_lager_description_is_preferred(self) -> None:
        item = shop_item(
            "未知品牌拉格",
            ShopItemKind.LAGER,
            "提升散证等级，+10 传闻 +2 可信度",
        )
        self.assertEqual(match_lager_hand_type(item), HandType.HIGH_CARD)

    def test_lager_name_fallback(self) -> None:
        item = shop_item("同心拉格", ShopItemKind.LAGER, "")
        self.assertEqual(match_lager_hand_type(item), HandType.FLUSH)


class PurchaseTrackingTests(unittest.TestCase):
    def test_informant_and_lager_purchases_build_context(self) -> None:
        state = RunScoringState()
        self.assertEqual(
            state.record_purchase(shop_item("宽容", ShopItemKind.INFORMANT)),
            "知情者 宽容（k18）",
        )
        self.assertEqual(
            state.record_purchase(
                shop_item(
                    "孤独拉格",
                    ShopItemKind.LAGER,
                    "提升散证等级，+10 传闻 +2 可信度",
                )
            ),
            "散证等级→2",
        )
        self.assertEqual(
            state.record_purchase(shop_item("孤独拉格", ShopItemKind.LAGER)),
            "散证等级→3",
        )
        context = state.scoring_context()
        self.assertEqual(
            [info.name for info in context.informants], ["宽容"]
        )
        self.assertEqual(context.levels, {HandType.HIGH_CARD: 3})

    def test_duplicate_informant_is_not_added_twice(self) -> None:
        state = RunScoringState()
        item = shop_item("宽容", ShopItemKind.INFORMANT)
        state.record_purchase(item)
        self.assertEqual(state.record_purchase(item), "知情者 宽容（已有记录）")
        self.assertEqual(len(state.informants), 1)

    def test_unknown_purchase_is_ignored(self) -> None:
        state = RunScoringState()
        self.assertIsNone(
            state.record_purchase(shop_item("不存在的知情者", ShopItemKind.INFORMANT))
        )
        self.assertIsNone(
            state.record_purchase(shop_item("火漆", ShopItemKind.SEAL))
        )
        self.assertEqual(state.informants, {})
        self.assertEqual(state.levels, {})

    def test_tracked_context_changes_evaluation(self) -> None:
        state = RunScoringState()
        state.record_purchase(shop_item("宽容", ShopItemKind.INFORMANT))
        cards = [
            Card(2, Suit.SNOWFLAKE),
            Card(5, Suit.SNOWFLAKE),
            Card(9, Suit.SNOWFLAKE),
            Card(13, Suit.SNOWFLAKE),
        ]
        result = evaluate_play(cards, context=state.scoring_context())
        self.assertEqual(result.hand_name, "同族")
        self.assertEqual(result.score, (50 + 2 + 5 + 9 + 10) * 6)

    def test_tasker_state_is_isolated_and_resettable(self) -> None:
        class FakeContext:
            def __init__(self) -> None:
                self.tasker = object()

        first = FakeContext()
        second = FakeContext()
        run_state(first).record_purchase(
            shop_item("宽容", ShopItemKind.INFORMANT)
        )
        self.assertEqual(len(run_state(first).informants), 1)
        self.assertEqual(len(run_state(second).informants), 0)
        run_state(first).reset()
        self.assertEqual(len(run_state(first).informants), 0)

    def test_tasker_wrappers_with_same_handle_share_state(self) -> None:
        class TaskerWrapper:
            def __init__(self, handle: int) -> None:
                self._handle = handle

        first_wrapper = TaskerWrapper(4242)
        second_wrapper = TaskerWrapper(4242)
        other_wrapper = TaskerWrapper(4243)
        run_state_for(first_wrapper).record_purchase(
            shop_item("宽容", ShopItemKind.INFORMANT)
        )
        self.assertEqual(len(run_state_for(second_wrapper).informants), 1)
        self.assertEqual(len(run_state_for(other_wrapper).informants), 0)

    def test_context_task_id_is_stable_across_remote_tasker_wrappers(self) -> None:
        class FakeJob:
            def __init__(self, job_id: int) -> None:
                self.job_id = job_id

        class TaskerWrapper:
            def __init__(self, handle: int) -> None:
                self._handle = handle

        class FakeContext:
            def __init__(self, task_id: int, tasker_handle: int) -> None:
                self.tasker = TaskerWrapper(tasker_handle)
                self._task_id = task_id

            def get_task_job(self) -> FakeJob:
                return FakeJob(self._task_id)

        shop_context = FakeContext(task_id=101, tasker_handle=1111)
        hand_context = FakeContext(task_id=101, tasker_handle=2222)
        other_task_context = FakeContext(task_id=102, tasker_handle=3333)
        run_state(shop_context).record_purchase(
            shop_item("宽容", ShopItemKind.INFORMANT)
        )
        # A new agent-server callback wraps the same task in a new remote
        # tasker handle; the task id still identifies the same run state.
        self.assertEqual(len(run_state(hand_context).informants), 1)
        self.assertEqual(len(run_state(other_task_context).informants), 0)


if __name__ == "__main__":
    unittest.main()
