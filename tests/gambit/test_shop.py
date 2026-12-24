import unittest

from agent.gambit.shop import (
    DEFAULT_SHOP_REROLL_THRESHOLD,
    ShopItem,
    ShopItemKind,
    ShopState,
    classify_shop_item,
    plan_shop_purchases,
    should_reroll_shop,
)


def item(index: int, name: str, kind: ShopItemKind, price: int) -> ShopItem:
    return ShopItem(
        index=index,
        name=name,
        description="",
        rarity="普通" if kind is ShopItemKind.INFORMANT else "",
        kind=kind,
        price=price,
        available=True,
    )


class ClassifyTests(unittest.TestCase):
    def test_lager(self) -> None:
        self.assertIs(
            classify_shop_item("琥珀拉格", "提升成对等级，+15传闻+2可信度", ""),
            ShopItemKind.LAGER,
        )

    def test_informant_by_rarity_tag(self) -> None:
        self.assertIs(
            classify_shop_item("镜中之冠", "打出的传闻包含双发类型 +10可信度", "普通"),
            ShopItemKind.INFORMANT,
        )

    def test_seal_by_description(self) -> None:
        self.assertIs(
            classify_shop_item(
                "炼金", "为1张选定传闻添加形变印记 (形变印记：可被视作任意花色)", ""
            ),
            ShopItemKind.SEAL,
        )

    def test_unknown(self) -> None:
        self.assertIs(classify_shop_item("???", "???", ""), ShopItemKind.UNKNOWN)


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.items = (
            ShopItem(
                0,
                "顺从与从",
                "打出的传闻包含连环类型 x3可信度 狡猾：可信度+10",
                "稀有",
                ShopItemKind.INFORMANT,
                11,
                True,
            ),
            item(1, "镜中之冠", ShopItemKind.INFORMANT, 5),
            item(2, "琥珀拉格", ShopItemKind.LAGER, 3),
            item(3, "炼金", ShopItemKind.SEAL, 3),
        )

    def state(self, clues: int = 25, informants: int = 0) -> ShopState:
        return ShopState(
            clues=clues,
            informants=informants,
            informant_cap=5,
            seals=0,
            seal_cap=2,
            items=self.items,
        )

    def test_informants_then_lager_and_skip_seal(self) -> None:
        decision = plan_shop_purchases(self.state())
        self.assertEqual(decision.item_indices, (0, 1, 2))

    def test_respects_informant_cap(self) -> None:
        decision = plan_shop_purchases(self.state(informants=5))
        self.assertEqual(decision.item_indices, (2,))

    def test_budget_skips_unaffordable_and_keeps_order(self) -> None:
        decision = plan_shop_purchases(self.state(clues=10))
        self.assertEqual(decision.item_indices, (1, 2))

    def test_no_money_buys_nothing(self) -> None:
        decision = plan_shop_purchases(self.state(clues=0))
        self.assertEqual(decision.item_indices, ())

    def test_zero_price_is_treated_as_invalid(self) -> None:
        items = list(self.items)
        items[2] = item(2, "琥珀拉格", ShopItemKind.LAGER, 0)
        state = ShopState(
            clues=10,
            informants=5,
            informant_cap=5,
            seals=0,
            seal_cap=2,
            items=tuple(items),
        )
        decision = plan_shop_purchases(state)
        self.assertEqual(decision.item_indices, ())

    def test_reroll_threshold_is_strictly_greater_than_16(self) -> None:
        base = self.state(clues=17)
        state = ShopState(
            clues=base.clues,
            informants=base.informants,
            informant_cap=base.informant_cap,
            seals=base.seals,
            seal_cap=base.seal_cap,
            items=base.items,
            reroll_box=(0, 0, 1, 1),
            reroll_price=4,
        )
        self.assertTrue(should_reroll_shop(state))
        self.assertFalse(
            should_reroll_shop(
                ShopState(
                    clues=DEFAULT_SHOP_REROLL_THRESHOLD,
                    informants=0,
                    informant_cap=5,
                    seals=0,
                    seal_cap=2,
                    items=self.items,
                    reroll_box=(0, 0, 1, 1),
                    reroll_price=4,
                )
            )
        )

    def test_missing_reroll_controls_are_safe(self) -> None:
        state = self.state(clues=25)
        self.assertFalse(should_reroll_shop(state))
        state = ShopState(
            clues=25,
            informants=0,
            informant_cap=5,
            seals=0,
            seal_cap=2,
            items=self.items,
            reroll_box=(0, 0, 1, 1),
            reroll_price=30,
        )
        self.assertFalse(should_reroll_shop(state))


if __name__ == "__main__":
    unittest.main()
