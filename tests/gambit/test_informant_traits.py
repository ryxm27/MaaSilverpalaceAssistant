import unittest

from agent.gambit.hand_eval import ScoringContext, evaluate_play
from agent.gambit.informants import (
    INFORMANT_TRAITS,
    match_informant_trait,
    resolve_informant_trait,
)
from agent.gambit.models import Card, Suit
from agent.gambit.run_state import RunScoringState
from agent.gambit.shop import ShopItem, ShopItemKind


def hand(*labels: str) -> list[Card]:
    suits = {"S": Suit.SNOWFLAKE, "F": Suit.FEATHER, "R": Suit.ROSE, "M": Suit.MOON}
    ranks = {**{str(rank): rank for rank in range(2, 11)}, "J": 11, "Q": 12, "K": 13, "A": 14}
    return [Card(ranks[label[:-1]], suits[label[-1]]) for label in labels]


def informant_item(name: str, description: str = "") -> ShopItem:
    return ShopItem(
        index=0,
        name=name,
        description=description,
        rarity="普通",
        kind=ShopItemKind.INFORMANT,
        price=4,
        available=True,
    )


class TraitCatalogTests(unittest.TestCase):
    def test_catalog_values_match_in_game_tooltip(self) -> None:
        self.assertEqual(
            {
                name: (trait.effect, trait.value)
                for name, trait in INFORMANT_TRAITS.items()
            },
            {
                "恐惧": ("chips", 50),
                "狡猾": ("mult", 10),
                "愉悦": ("multiplier", 1.5),
                "狂热": ("cap", 1),
            },
        )

    def test_match_trait_from_ocr_text_and_resolve(self) -> None:
        self.assertEqual(
            match_informant_trait("打出的传闻包含连环类型 x3可信度 狡猾：可信度+10").name,  # type: ignore[union-attr]
            "狡猾",
        )
        self.assertEqual(
            match_informant_trait("恐惧\n传闻+50").name,  # type: ignore[union-attr]
            "恐惧",
        )
        self.assertEqual(resolve_informant_trait("愉悦").value, 1.5)
        self.assertEqual(resolve_informant_trait("狂热").effect, "cap")
        self.assertIsNone(match_informant_trait("含双发 +60 传闻"))
        with self.assertRaises(KeyError):
            resolve_informant_trait("不存在的特质")


class TraitScoringTests(unittest.TestCase):
    @staticmethod
    def _context(informants: tuple[str, ...], traits: dict[int, str]) -> ScoringContext:
        return ScoringContext(informants=informants, informant_traits=traits)

    def test_fear_sly_delight_and_zeal(self) -> None:
        cards = hand("4S", "4M")  # pair: 38 chips x 2 mult
        base = evaluate_play(cards, context=self._context(("特权",), {}))
        self.assertEqual(base.score, 76)

        fear = evaluate_play(
            cards, context=self._context(("特权",), {48: "恐惧"})
        )
        self.assertEqual((fear.chips, fear.mult, fear.score), (88, 2, 176))
        self.assertIn("特权(恐惧)传闻+50", fear.formula)

        sly = evaluate_play(
            cards, context=self._context(("特权",), {48: "狡猾"})
        )
        self.assertEqual((sly.chips, sly.mult, sly.score), (38, 12, 456))
        self.assertIn("特权(狡猾)可信度+10", sly.formula)

        delight = evaluate_play(
            cards, context=self._context(("特权",), {48: "愉悦"})
        )
        self.assertAlmostEqual(delight.mult, 3)
        self.assertEqual(delight.score, 114)
        self.assertIn("特权(愉悦)可信度×1.5", delight.formula)

        zeal = evaluate_play(
            cards, context=self._context(("特权",), {48: "狂热"})
        )
        self.assertEqual((zeal.chips, zeal.mult, zeal.score), (38, 2, 76))

    def test_additive_trait_is_before_delight_multiplier(self) -> None:
        cards = hand("4S", "4M")
        result = evaluate_play(
            cards,
            context=self._context(("特权", "挑剔"), {48: "狡猾", 49: "愉悦"}),
        )
        self.assertEqual((result.chips, result.score), (38, 38 * 18))
        self.assertAlmostEqual(result.mult, 18)

        stacked = evaluate_play(
            cards,
            context=self._context(("特权", "挑剔"), {48: "愉悦", 49: "愉悦"}),
        )
        self.assertAlmostEqual(stacked.mult, 4.5)
        self.assertEqual(stacked.score, 171)

    def test_trait_applies_once_per_play_not_per_scoring_card(self) -> None:
        cards = hand("2S", "4S", "6S", "8S", "10S")
        no_trait = evaluate_play(
            cards,
            context=self._context(("储君之冠",), {}),
        )
        fear = evaluate_play(
            cards,
            context=self._context(("储君之冠",), {72: "恐惧"}),
        )
        self.assertEqual(no_trait.chips, 95)
        self.assertEqual(no_trait.mult, 16)
        self.assertEqual(fear.chips, 145)
        self.assertEqual(fear.score, 145 * 16)
        self.assertEqual(fear.formula.count("储君之冠(恐惧)"), 1)


class TraitRunStateTests(unittest.TestCase):
    def test_purchase_records_trait_and_context_uses_it(self) -> None:
        state = RunScoringState()
        line = state.record_purchase(
            informant_item("特权", "手牌上限+1 狡猾：可信度+10")
        )
        self.assertEqual(line, "知情者 特权（k48，狡猾）")
        self.assertEqual(state.informant_traits[48].name, "狡猾")
        self.assertIn("特权(狡猾)", state.describe())

        result = evaluate_play(
            hand("4S", "4M"), context=state.scoring_context()
        )
        self.assertEqual((result.chips, result.mult, result.score), (38, 12, 456))
        state.reset()
        self.assertEqual(state.informant_traits, {})

    def test_unknown_trait_in_context_is_rejected(self) -> None:
        with self.assertRaises(KeyError):
            ScoringContext(informant_traits={48: "不存在的特质"})


if __name__ == "__main__":
    unittest.main()
