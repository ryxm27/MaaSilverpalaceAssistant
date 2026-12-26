from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Sequence

from .informants import match_known_informant


class ShopItemKind(str, Enum):
    INFORMANT = "informant"
    LAGER = "lager"
    SEAL = "seal"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ShopItem:
    index: int
    name: str
    description: str
    rarity: str
    kind: ShopItemKind
    price: Optional[int]
    available: bool
    buy_box: Optional[tuple[int, int, int, int]] = None


@dataclass(frozen=True)
class ShopState:
    clues: int
    informants: int
    informant_cap: int
    seals: int
    seal_cap: int
    items: tuple[ShopItem, ...]
    next_box: Optional[tuple[int, int, int, int]] = None
    reroll_box: Optional[tuple[int, int, int, int]] = None
    reroll_price: Optional[int] = None


@dataclass(frozen=True)
class ShopDecision:
    item_indices: tuple[int, ...]
    reason: str


def classify_shop_item(
    name: str,
    description: str,
    rarity: str,
) -> ShopItemKind:
    """Classify a shop item from OCR fields.

    Only lager and informant are ever selected for purchase.  Wax seals are
    recognized so they can be skipped explicitly; anything uncertain is left
    alone.
    """
    name = name.strip()
    description = description.strip()
    rarity = rarity.strip()
    combined = f"{name}\n{description}"

    if "拉格" in name:
        return ShopItemKind.LAGER
    # Informants carry a rarity tag ("普通"/"罕见"/"稀有") in the upper-right
    # corner of their item card. Seals and lagers do not.
    if rarity:
        return ShopItemKind.INFORMANT
    if "印记" in combined or "选定传闻" in combined:
        return ShopItemKind.SEAL
    if "提升" in combined and "等级" in combined:
        return ShopItemKind.LAGER
    return ShopItemKind.UNKNOWN


def plan_shop_purchases(state: ShopState) -> ShopDecision:
    """Choose a priority-ordered list of affordable shop items.

    Simplified policy requested for the first version:
      1. buy informants, up to the informant cap;
      2. then buy lagers;
      3. never buy wax seals / consumables or unknown items.

    Items are considered in their displayed order within each category. The
    action executes the list one purchase at a time and re-reads the shop, so
    this function is only a snapshot plan.
    """
    budget = state.clues
    informant_slots = max(0, state.informant_cap - state.informants)
    selected: list[int] = []

    def can_buy(item: ShopItem) -> bool:
        return (
            item.available
            and item.price is not None
            and item.price > 0
            and item.price <= budget
        )

    for item in state.items:
        if item.kind is not ShopItemKind.INFORMANT:
            continue
        if informant_slots <= 0:
            break
        # Whitelist: only buy informants whose names/effects are known from
        # the reference catalog.  Unknown or ambiguous informant names are
        # skipped instead of being bought blindly.
        if match_known_informant(item.name) is None:
            continue
        if can_buy(item):
            selected.append(item.index)
            assert item.price is not None
            budget -= item.price
            informant_slots -= 1

    for item in state.items:
        if item.kind is not ShopItemKind.LAGER:
            continue
        if can_buy(item):
            selected.append(item.index)
            assert item.price is not None
            budget -= item.price

    reason = (
        f"仅购买白名单内已知效果的知情者（剩余名额 {informant_slots}），"
        "其次购买拉格；跳过未知效果知情者、火漆印章与未知道具"
    )
    return ShopDecision(tuple(selected), reason)


# The shop's reroll button is visible even when the player cannot afford the
# next reroll.  Treat "more than 16" as the point at which the remaining
# insider info is worth spending on another shop refresh.
DEFAULT_SHOP_REROLL_THRESHOLD = 16


def should_reroll_shop(
    state: ShopState,
    threshold: int = DEFAULT_SHOP_REROLL_THRESHOLD,
) -> bool:
    """Whether another reroll should be attempted in this shop.

    The caller buys all currently desirable items first, then checks this
    predicate.  Rerolls need a readable price and enough insider info; an
    unknown button/price is treated as "do not reroll" rather than risking a
    blind click.
    """
    if state.clues <= threshold:
        return False
    if state.reroll_box is None or state.reroll_price is None:
        return False
    if state.reroll_price <= 0:
        return False
    return state.reroll_price <= state.clues
