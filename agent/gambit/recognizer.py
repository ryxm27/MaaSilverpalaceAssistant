from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

import numpy as np

from .models import Card, GameHud, RecognitionError, RANK_VALUES, Suit
from .reward import RewardState
from .shop import ShopItem, ShopState, classify_shop_item

Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class OcrHit:
    text: str
    box: Box
    score: float


@dataclass(frozen=True)
class TemplateHit:
    box: Box
    score: float


# All coordinates are in the standardized 1280x720 recognition image.
MY_SCORE_ROI: Box = (1000, 80, 200, 50)
TARGET_SCORE_ROI: Box = (1140, 80, 140, 50)
ROUND_ROI: Box = (1080, 30, 100, 50)
# The clue number OCR is sensitive to cropping: a wide ROI can include the
# book icon, while a tight ROI can make a single digit look like a letter.
# Try several crops and accept the first result that is purely digits.
INFO_ROI: Box = (220, 10, 100, 50)
INFO_ROI_CANDIDATES: tuple[Box, ...] = (
    INFO_ROI,
    (205, 20, 100, 45),
    (240, 20, 80, 35),
    (220, 20, 80, 40),
)
PLAY_ROI: Box = (750, 430, 140, 60)
DISCARD_ROI: Box = (390, 430, 140, 60)
INFORMANT_ROI: Box = (150, 70, 120, 45)
SEAL_ROI: Box = (1010, 205, 130, 45)
HAND_COUNT_ROI: Box = (590, 650, 100, 35)
DECK_ROI: Box = (1020, 650, 100, 45)
RESET_ROI: Box = (190, 515, 100, 40)

# Table Service (shop) layout on the normalized 1280x720 image.
SHOP_TITLE_ROI: Box = (260, 135, 180, 60)
# Use multiple crops for the same reason as the in-run HUD: the clue icon and
# single-digit values are sensitive to the exact ROI.
SHOP_CLUES_ROI: Box = (220, 25, 80, 35)
SHOP_CLUES_ROI_CANDIDATES: tuple[Box, ...] = (
    SHOP_CLUES_ROI,
    (220, 20, 80, 40),
    (205, 20, 100, 45),
    (225, 25, 45, 35),
    (220, 10, 100, 50),
    (240, 20, 80, 35),
)
SHOP_INFORMANT_ROI: Box = (170, 130, 130, 40)
SHOP_SEAL_ROI: Box = (1015, 260, 140, 50)
SHOP_NEXT_ROI: Box = (740, 620, 170, 50)
SHOP_REROLL_ROI: Box = (430, 620, 170, 50)
SHOP_REROLL_PRICE_ROIS: tuple[Box, ...] = (
    (395, 625, 50, 40),
    (385, 625, 70, 40),
    (400, 620, 80, 45),
)
SHOP_SLOT_ROIS: tuple[Box, ...] = (
    (288, 180, 350, 145),
    (650, 180, 350, 145),
    (288, 330, 350, 145),
    (650, 330, 350, 145),
)
SHOP_BUY_CENTERS: tuple[tuple[int, int], ...] = (
    (586, 317),
    (946, 317),
    (586, 465),
    (946, 465),
)

# Post-run contention reward screen (after a successful full run).
REWARD_TITLE_ROI: Box = (500, 95, 300, 70)
REWARD_FREE_TIME_ROI: Box = (1130, 15, 150, 45)
REWARD_QUANTITY_ROI: Box = (590, 375, 100, 45)
REWARD_COST_ROI: Box = (650, 590, 600, 60)

MY_SCORE_EXPECTED = r"我方\s*[：:]\s*(\d[\d,]*)"
TARGET_SCORE_EXPECTED = r"对方\s*[：:]\s*(\d[\d,]*)"
ROUND_EXPECTED = r"回合\s*(\d+)\s*/\s*(\d+)"
INFO_EXPECTED = r"^\s*(\d+)\s*$"
PLAY_COUNT_EXPECTED = r"出牌\s*[（(]\s*(\d+)\s*[）)]"
DISCARD_COUNT_EXPECTED = r"弃牌\s*[（(]\s*(\d+)\s*[）)]"
INFORMANT_EXPECTED = r"知情者\s*(\d+)\s*/\s*(\d+)"
SEAL_EXPECTED = r"火漆印章\s*(\d+)\s*/\s*(\d+)"
HAND_COUNT_EXPECTED = r"^(\d+)\s*/\s*(\d+)$"
RESET_EXPECTED = r"^重置$"
RANK_EXPECTED = r"^(?:10|[2-9]|J|j|！|!|Q|K|A)$"
RANK_OCR_ALIASES = {"J": 11, "j": 11, "！": 11, "!": 11}
ROUND_RESULT_EXPECTED = r"^(?:竞秘成功|竞秘失败)$"
SCORING_OVERLAY_EXPECTED = r"本次出牌得分"
SHOP_TITLE_EXPECTED = r"^桌边服务$"
SHOP_CLUES_EXPECTED = r"^(\d+)$"
SHOP_INFORMANT_EXPECTED = r"知情者\s*(\d+)\s*/\s*(\d+)"
SHOP_SEAL_EXPECTED = r"火漆印章\s*(\d+)\s*/\s*(\d+)"
SHOP_NEXT_EXPECTED = r"^下一回合$"
SHOP_REROLL_EXPECTED = r"^更换$"
SHOP_REROLL_PRICE_EXPECTED = r"^(\d+)$"
REWARD_TITLE_EXPECTED = r"^竞秘成功$"
REWARD_QUANTITY_EXPECTED = r"^(\d+)\s*/\s*(\d+)$"
REWARD_FREE_TIME_EXPECTED = r"^(\d+)\s*/\s*(\d+)"
REWARD_COST_EXPECTED = r"消耗\s*[：:]\s*(\d+)"
REWARD_CLAIM_EXPECTED = r"^领取奖励$"
REWARD_SKIP_EXPECTED = r"^跳过"
REWARD_RETRY_EXPECTED = r"^重新挑战$"
REWARD_EXIT_EXPECTED = r"^退出$"
REWARD_CANCEL_EXPECTED = r"^取消$"
REWARD_SUPPLEMENT_EXPECTED = r"补充|行程不足|购买铁币|铁币不足"
OVERTIME_PLAY_EXPECTED = r"^红藤尽头$"
OVERTIME_SETTLE_EXPECTED = r"^结算$"

CARD_LEFT = 351
CARD_STRIDE = 74
CARD_TOP = 537
CARD_WIDTH = 76
CARD_HEIGHT = 115
CARD_CLICK_Y = 594
# Dynamic card slots can be slightly off, especially with a 9-card hand.
# Try the tight primary ROI first, then fall back to shifted/wider crops.
RANK_ROI_OFFSET: Box = (2, 534, 30, 38)
RANK_ROI_FALLBACKS: tuple[Box, ...] = (
    (-6, 530, 40, 46),
    (-8, 528, 48, 50),
)
SUIT_SMALL_ROI_OFFSET: Box = (0, 545, 30, 40)

FACE_RANKS = {11, 12, 13}
SUIT_COLOR_ROI_OFFSET: Box = (8, 555, 60, 95)
SUIT_REF_HUES = {
    Suit.MOON: 42.0,
    Suit.SNOWFLAKE: 220.0,
    Suit.ROSE: 357.0,
    Suit.FEATHER: 163.0,
}
SUIT_NAMES: tuple[Suit, ...] = (
    Suit.MOON,
    Suit.SNOWFLAKE,
    Suit.ROSE,
    Suit.FEATHER,
)

HAND_SEARCH_X0 = 300
HAND_SEARCH_X1 = 1000
HAND_BRIGHT_Y0 = 540
HAND_BRIGHT_Y1 = 645
CARD_LAYOUT_WIDTH = 74


@dataclass(frozen=True)
class HandState:
    cards: tuple[Card, ...]
    card_lefts: tuple[int, ...]
    card_width: int

    @property
    def card_count(self) -> int:
        return len(self.cards)

    def click_x(self, index: int) -> int:
        return self.card_lefts[index] + self.card_width // 2


def box_xywh(box: Any) -> Box:
    if hasattr(box, "x"):
        return int(box.x), int(box.y), int(box.w), int(box.h)
    values = tuple(int(v) for v in box)
    if len(values) != 4:
        raise ValueError(f"invalid box: {box!r}")
    return values  # type: ignore[return-value]


def box_center(box: Box) -> tuple[int, int]:
    x, y, w, h = box
    return x + w // 2, y + h // 2


class Recognizer:
    """Recognize the HUD and hand using MaaFramework-backed callbacks."""

    def __init__(
        self,
        ocr: Callable[..., list[OcrHit]],
        match: Callable[[Any, str, Box, float], Optional[TemplateHit]],
    ) -> None:
        self._ocr = ocr
        self._match = match

    def _ocr_best(
        self,
        image: Any,
        roi: Box,
        expected: str,
        only_rec: bool = False,
    ) -> Optional[OcrHit]:
        hits = self._ocr(image, roi, expected, only_rec)
        if not hits:
            return None
        return max(hits, key=lambda hit: hit.score)

    def _require_ocr(
        self,
        image: Any,
        roi: Box,
        expected: str,
        name: str,
        only_rec: bool = False,
    ) -> tuple[OcrHit, re.Match[str]]:
        hit = self._ocr_best(image, roi, expected, only_rec)
        if hit is None:
            raise RecognitionError(f"{name} 识别失败 (OCR expected={expected!r})")
        match = re.search(expected, hit.text)
        if match is None:
            raise RecognitionError(f"{name} 文本不符合预期: {hit.text!r}")
        return hit, match

    def _require_ocr_candidates(
        self,
        image: Any,
        rois: tuple[Box, ...],
        expected: str,
        name: str,
    ) -> tuple[OcrHit, re.Match[str]]:
        for roi in rois:
            hits = sorted(self._ocr(image, roi, expected), key=lambda h: h.score, reverse=True)
            for hit in hits:
                match = re.search(expected, hit.text)
                if match is not None:
                    return hit, match
        raise RecognitionError(f"{name} 识别失败 (OCR expected={expected!r})")

    def has_hand_controls(self, image: Any) -> bool:
        return bool(
            self._ocr_best(image, PLAY_ROI, PLAY_COUNT_EXPECTED)
            or self._ocr_best(image, DISCARD_ROI, DISCARD_COUNT_EXPECTED)
        )

    def read_play_count(self, image: Any) -> Optional[int]:
        hit = self._ocr_best(image, PLAY_ROI, PLAY_COUNT_EXPECTED)
        if hit is None:
            return None
        match = re.search(PLAY_COUNT_EXPECTED, hit.text)
        return int(match.group(1)) if match is not None else None

    def read_discard_count(self, image: Any) -> Optional[int]:
        hit = self._ocr_best(image, DISCARD_ROI, DISCARD_COUNT_EXPECTED)
        if hit is None:
            return None
        match = re.search(DISCARD_COUNT_EXPECTED, hit.text)
        return int(match.group(1)) if match is not None else None

    def is_round_result(self, image: Any) -> bool:
        return self._ocr_best(
            image, (0, 0, 1280, 720), ROUND_RESULT_EXPECTED
        ) is not None

    def is_run_result(self, image: Any) -> bool:
        return self._ocr_best(
            image, (0, 0, 1280, 720), r"^窥秘度"
        ) is not None

    def is_scoring_overlay(self, image: Any) -> bool:
        return self._ocr_best(
            image, (0, 0, 1280, 720), SCORING_OVERLAY_EXPECTED
        ) is not None

    def detect_card_lefts(self, image: Any, card_count: int) -> tuple[int, ...]:
        """Locate the hand's horizontal card slots.

        The game keeps eight cards at 74px stride and tightens the stride when
        shop upgrades raise the hand limit (for example nine cards at about
        66px stride). Locate the white card strip instead of hard-coding the
        slot count.
        """
        if card_count < 1:
            raise RecognitionError(f"无效的手牌数量: {card_count}")
        if isinstance(image, np.ndarray) and image.ndim == 3:
            band = image[
                HAND_BRIGHT_Y0:HAND_BRIGHT_Y1,
                HAND_SEARCH_X0:HAND_SEARCH_X1,
                :3,
            ]
            if band.size:
                # Cards are near-white; the table/character art behind them is
                # much more saturated and darker.
                values = band.astype(np.float32)
                bright = values.mean(axis=2) > 175.0
                chroma = values.max(axis=2) - values.min(axis=2)
                white = bright & (chroma < 80.0)
                active = white.mean(axis=0) > 0.30
                runs: list[tuple[int, int]] = []
                start: Optional[int] = None
                for offset, enabled in enumerate(active):
                    if enabled and start is None:
                        start = offset
                    if start is not None and (not enabled or offset == len(active) - 1):
                        end = offset if not enabled else offset + 1
                        runs.append((start, end))
                        start = None
                if runs:
                    # Merge tiny gaps caused by card artwork, then take the
                    # widest run.
                    merged: list[tuple[int, int]] = [runs[0]]
                    for run_start, run_end in runs[1:]:
                        prev_start, prev_end = merged[-1]
                        if run_start - prev_end <= 8:
                            merged[-1] = (prev_start, run_end)
                        else:
                            merged.append((run_start, run_end))
                    run_start, run_end = max(
                        merged, key=lambda pair: pair[1] - pair[0]
                    )
                    if run_end - run_start >= 100:
                        left = HAND_SEARCH_X0 + run_start
                        span = run_end - run_start
                        if card_count == 1:
                            return (left,)
                        stride = (span - CARD_LAYOUT_WIDTH) / (card_count - 1)
                        return tuple(
                            round(left + i * stride) for i in range(card_count)
                        )
        # Fallback for the original 8-card layout (useful for offline tests or
        # screenshots where the white-strip detector cannot run).
        if card_count == 8:
            return tuple(CARD_LEFT + i * CARD_STRIDE for i in range(8))
        raise RecognitionError(f"无法定位 {card_count} 张手牌的牌位")

    def hand_ranks_readable(self, image: Any, card_count: int) -> bool:
        try:
            lefts = self.detect_card_lefts(image, card_count)
            for index, x0 in enumerate(lefts):
                self._read_rank(image, index, x0)
        except RecognitionError:
            return False
        return True

    def read_hud(self, image: Any) -> GameHud:
        my_hit, my_match = self._require_ocr(
            image, MY_SCORE_ROI, MY_SCORE_EXPECTED, "我方得分"
        )
        target_hit, target_match = self._require_ocr(
            image, TARGET_SCORE_ROI, TARGET_SCORE_EXPECTED, "对方得分"
        )
        round_hit, round_match = self._require_ocr(
            image, ROUND_ROI, ROUND_EXPECTED, "回合数"
        )
        info_hit, info_match = self._require_ocr_candidates(
            image, INFO_ROI_CANDIDATES, INFO_EXPECTED, "秘密线索"
        )
        play_hit, play_match = self._require_ocr(
            image, PLAY_ROI, PLAY_COUNT_EXPECTED, "出牌次数"
        )
        discard_hit, discard_match = self._require_ocr(
            image, DISCARD_ROI, DISCARD_COUNT_EXPECTED, "弃牌次数"
        )
        informant_hit, informant_match = self._require_ocr(
            image, INFORMANT_ROI, INFORMANT_EXPECTED, "知情者数量"
        )
        seal_hit, seal_match = self._require_ocr(
            image, SEAL_ROI, SEAL_EXPECTED, "火漆印章数量"
        )

        hand_count: Optional[int] = None
        deck_count: Optional[int] = None
        try:
            _, hand_match = self._require_ocr(
                image, HAND_COUNT_ROI, HAND_COUNT_EXPECTED, "手牌数量"
            )
            hand_count = int(hand_match.group(1))
        except RecognitionError:
            pass
        try:
            _, deck_match = self._require_ocr(
                image, DECK_ROI, HAND_COUNT_EXPECTED, "牌堆数量"
            )
            deck_count = int(deck_match.group(1))
        except RecognitionError:
            pass

        return GameHud(
            round_index=int(round_match.group(1)),
            round_total=int(round_match.group(2)),
            current_score=int(my_match.group(1).replace(",", "")),
            target_score=int(target_match.group(1).replace(",", "")),
            plays_left=int(play_match.group(1)),
            discards_left=int(discard_match.group(1)),
            insider_info=int(info_match.group(1)),
            informants=int(informant_match.group(1)),
            informant_cap=int(informant_match.group(2)),
            seals=int(seal_match.group(1)),
            seal_cap=int(seal_match.group(2)),
            hand_count=hand_count,
            deck_count=deck_count,
            play_box=play_hit.box,
            discard_box=discard_hit.box,
        )

    def read_reset_box(self, image: Any) -> Optional[Box]:
        hit = self._ocr_best(image, RESET_ROI, RESET_EXPECTED)
        return hit.box if hit is not None else None

    def is_shop_screen(self, image: Any) -> bool:
        return self._ocr_best(image, SHOP_TITLE_ROI, SHOP_TITLE_EXPECTED) is not None

    def read_shop_clues(self, image: Any) -> Optional[int]:
        for roi in SHOP_CLUES_ROI_CANDIDATES:
            hits = sorted(
                self._ocr(image, roi, SHOP_CLUES_EXPECTED),
                key=lambda h: h.score,
                reverse=True,
            )
            for hit in hits:
                match = re.search(SHOP_CLUES_EXPECTED, hit.text)
                if match is not None:
                    return int(match.group(1))
        return None

    def read_shop_state(self, image: Any) -> ShopState:
        if not self.is_shop_screen(image):
            raise RecognitionError("当前画面不是桌边服务商店")
        _, clues_match = self._require_ocr_candidates(
            image, SHOP_CLUES_ROI_CANDIDATES, SHOP_CLUES_EXPECTED, "秘密线索"
        )
        _, informant_match = self._require_ocr(
            image, SHOP_INFORMANT_ROI, SHOP_INFORMANT_EXPECTED, "知情者数量"
        )
        _, seal_match = self._require_ocr(
            image, SHOP_SEAL_ROI, SHOP_SEAL_EXPECTED, "火漆印章数量"
        )

        items: list[ShopItem] = []
        for index, (slot_x, slot_y, _, _) in enumerate(SHOP_SLOT_ROIS):
            hits = self._ocr(image, SHOP_SLOT_ROIS[index], r".+")
            top_hits = [hit for hit in hits if hit.box[1] < slot_y + 100]
            bottom_hits = [hit for hit in hits if hit.box[1] >= slot_y + 100]
            rarity_hits = [
                hit
                for hit in top_hits
                if hit.box[0] > slot_x + 250 and hit.box[1] < slot_y + 50
            ]
            name_hits = [
                hit
                for hit in top_hits
                if hit.box[0] <= slot_x + 250 and hit.box[1] < slot_y + 50
            ]
            name_hit = (
                min(name_hits, key=lambda hit: (hit.box[1], -hit.score))
                if name_hits
                else None
            )
            name = name_hit.text.strip() if name_hit is not None else ""
            rarity = " ".join(hit.text.strip() for hit in rarity_hits).strip()
            description = " ".join(
                hit.text.strip()
                for hit in top_hits
                if hit is not name_hit and hit not in rarity_hits
            ).strip()

            available = any("购买" in hit.text for hit in bottom_hits)
            # Thumbnail artwork can produce stray OCR text such as "D000".
            # The price/button row sits on the right half of the card, so keep
            # only right-side hits when parsing the price.
            price_hits = [
                hit for hit in bottom_hits if hit.box[0] > slot_x + 200
            ]
            bottom_text = " ".join(
                hit.text for hit in sorted(price_hits, key=lambda hit: hit.box[0])
            )
            price_matches = re.findall(r"\d+", bottom_text)
            # The price sits before the "购买" label. Pick the left-most number
            # in the button row; combined OCR such as "11购买" still works.
            price = int(price_matches[0]) if price_matches else None

            buy_box: Optional[Box] = None
            if available:
                center_x, center_y = SHOP_BUY_CENTERS[index]
                buy_box = (center_x - 8, center_y - 8, 16, 16)
            items.append(
                ShopItem(
                    index=index,
                    name=name,
                    description=description,
                    rarity=rarity,
                    kind=classify_shop_item(name, description, rarity),
                    price=price,
                    available=available,
                    buy_box=buy_box,
                )
            )

        next_hit = self._ocr_best(image, SHOP_NEXT_ROI, SHOP_NEXT_EXPECTED)
        reroll_hit = self._ocr_best(
            image, SHOP_REROLL_ROI, SHOP_REROLL_EXPECTED
        )
        reroll_price: Optional[int] = None
        if reroll_hit is not None:
            for price_roi in SHOP_REROLL_PRICE_ROIS:
                price_hits = sorted(
                    self._ocr(
                        image, price_roi, SHOP_REROLL_PRICE_EXPECTED
                    ),
                    key=lambda hit: hit.score,
                    reverse=True,
                )
                for price_hit in price_hits:
                    price_match = re.search(
                        SHOP_REROLL_PRICE_EXPECTED, price_hit.text
                    )
                    if price_match is not None:
                        reroll_price = int(price_match.group(1))
                        break
                if reroll_price is not None:
                    break
        return ShopState(
            clues=int(clues_match.group(1)),
            informants=int(informant_match.group(1)),
            informant_cap=int(informant_match.group(2)),
            seals=int(seal_match.group(1)),
            seal_cap=int(seal_match.group(2)),
            items=tuple(items),
            next_box=next_hit.box if next_hit is not None else None,
            reroll_box=reroll_hit.box if reroll_hit is not None else None,
            reroll_price=reroll_price,
        )

    def find_text_box(
        self,
        image: Any,
        expected: str,
        roi: Box = (0, 0, 1280, 720),
    ) -> Optional[Box]:
        hit = self._ocr_best(image, roi, expected)
        return hit.box if hit is not None else None

    def is_reward_screen(self, image: Any) -> bool:
        return self.find_text_box(image, REWARD_CLAIM_EXPECTED) is not None

    def is_post_run_screen(self, image: Any) -> bool:
        if self.find_text_box(image, REWARD_CLAIM_EXPECTED) is not None:
            return False
        has_retry = self.find_text_box(image, REWARD_RETRY_EXPECTED) is not None
        has_exit = self.find_text_box(image, REWARD_EXIT_EXPECTED) is not None
        return has_retry or has_exit

    def is_run_success(self, image: Any) -> bool:
        return (
            self._ocr_best(image, REWARD_TITLE_ROI, REWARD_TITLE_EXPECTED)
            is not None
        )

    def is_run_failure(self, image: Any) -> bool:
        return (
            self._ocr_best(image, REWARD_TITLE_ROI, r"^竞秘失败$") is not None
        )

    def is_level_select(self, image: Any) -> bool:
        return self.find_text_box(image, r"^开始竞秘$") is not None

    def is_main_menu(self, image: Any) -> bool:
        return self.find_text_box(image, r"^挑战$") is not None

    def is_lobby_screen(self, image: Any) -> bool:
        return self.is_level_select(image) or self.is_main_menu(image)

    def is_round_started(self, image: Any) -> bool:
        return self.find_text_box(image, r"^回合开始$") is not None

    def is_hand_ready(self, image: Any) -> bool:
        return (
            self.find_text_box(image, r"^出牌\s*[（(]\d+[）)]$") is not None
            or self.find_text_box(image, r"^弃牌\s*[（(]\d+[）)]$") is not None
        )

    def is_supplement_popup(self, image: Any) -> bool:
        return (
            self._ocr_best(image, (0, 0, 1280, 720), REWARD_SUPPLEMENT_EXPECTED)
            is not None
        )

    def read_free_time(self, image: Any) -> tuple[Optional[int], Optional[int]]:
        hit = self._ocr_best(
            image, REWARD_FREE_TIME_ROI, REWARD_FREE_TIME_EXPECTED
        )
        if hit is None:
            return None, None
        match = re.search(REWARD_FREE_TIME_EXPECTED, hit.text)
        if match is None:
            return None, None
        return int(match.group(1)), int(match.group(2))

    def read_reward_state(self, image: Any) -> RewardState:
        success = (
            self._ocr_best(image, REWARD_TITLE_ROI, REWARD_TITLE_EXPECTED)
            is not None
        )
        free_time, free_time_cap = self.read_free_time(image)

        selected: Optional[int] = None
        max_selected: Optional[int] = None
        quantity_hit = self._ocr_best(
            image, REWARD_QUANTITY_ROI, REWARD_QUANTITY_EXPECTED
        )
        if quantity_hit is not None:
            quantity_match = re.search(
                REWARD_QUANTITY_EXPECTED, quantity_hit.text
            )
            if quantity_match is not None:
                selected = int(quantity_match.group(1))
                max_selected = int(quantity_match.group(2))

        cost: Optional[int] = None
        cost_hit = self._ocr_best(image, REWARD_COST_ROI, REWARD_COST_EXPECTED)
        if cost_hit is None:
            cost_hit = self._ocr_best(
                image, (0, 0, 1280, 720), REWARD_COST_EXPECTED
            )
        if cost_hit is not None:
            cost_match = re.search(REWARD_COST_EXPECTED, cost_hit.text)
            if cost_match is not None:
                cost = int(cost_match.group(1))

        return RewardState(
            success=success,
            free_time=free_time,
            free_time_cap=free_time_cap,
            selected=selected,
            max_selected=max_selected,
            cost=cost,
            claim_box=self.find_text_box(image, REWARD_CLAIM_EXPECTED),
            skip_box=self.find_text_box(image, REWARD_SKIP_EXPECTED),
            retry_box=self.find_text_box(image, REWARD_RETRY_EXPECTED),
            exit_box=self.find_text_box(image, REWARD_EXIT_EXPECTED),
        )

    def _read_rank(self, image: Any, card_index: int, x0: int) -> int:
        hit = None
        for dx, y, w, h in (RANK_ROI_OFFSET, *RANK_ROI_FALLBACKS):
            roi = (x0 + dx, y, w, h)
            for only_rec in (False, True):
                hit = self._ocr_best(image, roi, RANK_EXPECTED, only_rec)
                if hit is not None:
                    break
            if hit is not None:
                break
        if hit is None:
            raise RecognitionError(f"第 {card_index + 1} 张牌的点数识别失败")
        text = hit.text.strip()
        if text in RANK_OCR_ALIASES:
            return RANK_OCR_ALIASES[text]
        if text not in RANK_VALUES:
            raise RecognitionError(
                f"第 {card_index + 1} 张牌的点数无法解析: {hit.text!r}"
            )
        return RANK_VALUES[text]

    def _read_suit_by_color(self, image: Any, x0: int) -> Optional[Suit]:
        """Classify a suit from the colored central emblem.

        Face-card emblems are partly covered by character silhouettes, and
        their tiny corner icons are not consistent enough for template
        matching. The emblem color is much more stable: moon=gold,
        snowflake=blue, rose=red, feather=green.
        """
        if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] < 3:
            return None
        dx, y, w, h = SUIT_COLOR_ROI_OFFSET
        patch = image[y : y + h, x0 + dx : x0 + dx + w]
        if patch.size == 0:
            return None
        # MaaFramework screenshots use OpenCV order (BGR).
        rgb = patch[..., :3][..., ::-1].astype(np.float32) / 255.0
        max_c = rgb.max(axis=2)
        min_c = rgb.min(axis=2)
        delta = max_c - min_c
        mask = delta > 0.18
        if int(mask.sum()) < 10:
            return None
        pts = rgb[mask]
        delta_pts = delta[mask]
        r, g, b = pts[:, 0], pts[:, 1], pts[:, 2]
        max_pts = pts.max(axis=1)
        hue = np.zeros(len(pts), dtype=np.float32)
        nonzero = delta_pts > 1e-6
        r_mask = nonzero & (max_pts == r)
        g_mask = nonzero & (max_pts == g) & ~r_mask
        b_mask = nonzero & (max_pts == b) & ~r_mask & ~g_mask
        hue[r_mask] = ((g[r_mask] - b[r_mask]) / delta_pts[r_mask]) % 6.0
        hue[g_mask] = (b[g_mask] - r[g_mask]) / delta_pts[g_mask] + 2.0
        hue[b_mask] = (r[b_mask] - g[b_mask]) / delta_pts[b_mask] + 4.0
        hue = (hue * 60.0) % 360.0
        angles = np.deg2rad(hue)
        mean_hue = (
            float(np.rad2deg(np.arctan2(np.sin(angles).mean(), np.cos(angles).mean())))
            % 360.0
        )
        suit, distance = min(
            (
                (
                    suit,
                    abs(((mean_hue - ref + 180.0) % 360.0) - 180.0),
                )
                for suit, ref in SUIT_REF_HUES.items()
            ),
            key=lambda item: item[1],
        )
        return suit if distance <= 45.0 else None

    def _read_suit(self, image: Any, card_index: int, rank: int, x0: int) -> Suit:
        color_suit = self._read_suit_by_color(image, x0)
        if color_suit is not None:
            return color_suit

        kind = "small" if rank in FACE_RANKS else "center"
        if kind == "small":
            dx, y, w, h = SUIT_SMALL_ROI_OFFSET
            roi = (x0 + dx, y, w, h)
        else:
            roi = (x0, CARD_TOP, CARD_WIDTH, CARD_HEIGHT)

        def score_for(template_kind: str) -> list[tuple[float, Suit]]:
            results: list[tuple[float, Suit]] = []
            for suit in SUIT_NAMES:
                template = f"gambit/suits/{template_kind}_{suit.value}.png"
                hit = self._match(image, template, roi, 0.0)
                results.append((hit.score if hit is not None else 0.0, suit))
            results.sort(reverse=True, key=lambda item: item[0])
            return results

        results = score_for(kind)
        if results[0][0] < 0.8 or results[0][0] - results[1][0] < 0.03:
            other = "center" if kind == "small" else "small"
            alternative = score_for(other)
            if alternative[0][0] > results[0][0]:
                results = alternative
        if results[0][0] < 0.8:
            raise RecognitionError(
                f"第 {card_index + 1} 张牌的花色匹配分数过低: {results[0][0]:.3f}"
            )
        if results[0][0] - results[1][0] < 0.03:
            raise RecognitionError(
                f"第 {card_index + 1} 张牌的花色匹配不够确定: "
                f"{results[0][1].value}={results[0][0]:.3f}, "
                f"{results[1][1].value}={results[1][0]:.3f}"
            )
        return results[0][1]

    def read_hand_state(
        self, image: Any, hud: Optional[GameHud] = None
    ) -> HandState:
        if hud is None:
            hud = self.read_hud(image)
        if hud.hand_count is None:
            raise RecognitionError("HUD 手牌数量识别失败，无法确定手牌槽位")
        card_count = hud.hand_count
        lefts = self.detect_card_lefts(image, card_count)
        cards: list[Card] = []
        for index, x0 in enumerate(lefts):
            rank = self._read_rank(image, index, x0)
            suit = self._read_suit(image, index, rank, x0)
            cards.append(Card(rank=rank, suit=suit))
        return HandState(
            cards=tuple(cards),
            card_lefts=lefts,
            card_width=CARD_WIDTH,
        )

    def read_hand(self, image: Any, hud: Optional[GameHud] = None) -> list[Card]:
        return list(self.read_hand_state(image, hud).cards)
