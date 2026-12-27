import unittest

from agent.gambit.informants import (
    INFORMANTS,
    KNOWN_INFORMANT_BY_ID,
    KNOWN_INFORMANT_BY_NAME,
    KNOWN_INFORMANTS,
    REFERENCE_INFORMANTS,
    UNMODELED_INFORMANTS,
    match_known_informant,
)
from agent.gambit.shop import (
    ShopItem,
    ShopItemKind,
    ShopState,
    plan_shop_purchases,
)


class KnownCatalogTests(unittest.TestCase):
    def test_whitelist_excludes_chaos_insignia_informants(self) -> None:
        self.assertEqual(len(KNOWN_INFORMANTS), 70)
        self.assertEqual(len({info.id for info in KNOWN_INFORMANTS}), 70)
        self.assertEqual(len({info.name for info in KNOWN_INFORMANTS}), 70)
        self.assertEqual(len(INFORMANTS), 70)
        self.assertEqual(len(REFERENCE_INFORMANTS), 39)
        self.assertEqual(len(UNMODELED_INFORMANTS), 0)
        self.assertEqual(
            {info.id for info in INFORMANTS}, set(range(1, 73)) - {37, 39}
        )
        self.assertNotIn(37, KNOWN_INFORMANT_BY_ID)
        self.assertNotIn(39, KNOWN_INFORMANT_BY_ID)
        self.assertIsNone(match_known_informant("混沌之冠"))
        self.assertIsNone(match_known_informant("混沌召唤"))

    def test_modeled_catalog_is_a_subset_of_whitelist(self) -> None:
        for informant in INFORMANTS:
            known = KNOWN_INFORMANT_BY_ID[informant.id]
            self.assertEqual(known.name, informant.name)
            self.assertIs(known.effect, informant)
        for known in KNOWN_INFORMANTS:
            self.assertIsNotNone(known.effect)

    def test_known_names_map_to_same_catalog_entry(self) -> None:
        for known in KNOWN_INFORMANTS:
            self.assertIs(KNOWN_INFORMANT_BY_NAME[known.name], known)


class KnownMatcherTests(unittest.TestCase):
    def test_exact_noisy_and_ocr_insertion_names(self) -> None:
        self.assertEqual(match_known_informant("宽容").id, 18)  # type: ignore[union-attr]
        self.assertEqual(match_known_informant("● 亲与爱").id, 19)  # type: ignore[union-attr]
        # OCR inserted one character in the test fixture name.
        self.assertEqual(match_known_informant("顺从与从").id, 30)  # type: ignore[union-attr]

    def test_extended_whitelist_informant_is_modeled(self) -> None:
        known = match_known_informant("苦修")
        self.assertIsNotNone(known)
        assert known is not None
        self.assertEqual(known.name, "苦修")
        self.assertIsNotNone(known.effect)
        assert known.effect is not None
        self.assertEqual(known.effect.effect, "counter")

    def test_single_character_noise_and_unknown_names(self) -> None:
        known = match_known_informant("苦休")
        self.assertIsNotNone(known)
        assert known is not None
        self.assertEqual(known.name, "苦修")
        self.assertIsNone(match_known_informant(""))
        self.assertIsNone(match_known_informant("不存在的知情者"))
        self.assertIsNone(match_known_informant("???"))


class ShopWhitelistTests(unittest.TestCase):
    def _item(
        self,
        index: int,
        name: str,
        kind: ShopItemKind,
        price: int,
    ) -> ShopItem:
        return ShopItem(
            index=index,
            name=name,
            description="",
            rarity="普通" if kind is ShopItemKind.INFORMANT else "",
            kind=kind,
            price=price,
            available=True,
        )

    def _state(self, clues: int = 25) -> ShopState:
        return ShopState(
            clues=clues,
            informants=0,
            informant_cap=5,
            seals=0,
            seal_cap=2,
            items=(
                self._item(0, "未知知情者", ShopItemKind.INFORMANT, 3),
                self._item(1, "苦修", ShopItemKind.INFORMANT, 5),
                self._item(2, "镜中之冠", ShopItemKind.INFORMANT, 5),
                self._item(3, "琥珀拉格", ShopItemKind.LAGER, 3),
            ),
        )

    def test_unknown_effect_informants_are_skipped(self) -> None:
        decision = plan_shop_purchases(self._state())
        self.assertEqual(decision.item_indices, (1, 2, 3))
        self.assertIn("白名单", decision.reason)

    def test_chaos_insignia_informants_are_not_purchased(self) -> None:
        state = ShopState(
            clues=25,
            informants=0,
            informant_cap=5,
            seals=0,
            seal_cap=2,
            items=(
                self._item(0, "混沌之冠", ShopItemKind.INFORMANT, 6),
                self._item(1, "混沌召唤", ShopItemKind.INFORMANT, 6),
                self._item(2, "苦修", ShopItemKind.INFORMANT, 5),
            ),
        )
        decision = plan_shop_purchases(state)
        self.assertEqual(decision.item_indices, (2,))

    def test_skipped_informant_does_not_consume_slot_or_budget(self) -> None:
        # 6 clues: can afford 苦修 (5) but not 镜中之冠 (5) or 拉格 (3)
        # after that.  The unknown item at index 0 must not consume anything.
        decision = plan_shop_purchases(self._state(clues=6))
        self.assertEqual(decision.item_indices, (1,))

        # Unknown/ambiguous informants still consume nothing.
        state = self._state(clues=5)
        self.assertEqual(plan_shop_purchases(state).item_indices, (1,))


if __name__ == "__main__":
    unittest.main()
