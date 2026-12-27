from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Union

# Rule tokens understood by the hand classifier. These come from informants that
# change how hands are formed (rather than adding chips/mult directly).
RULE_TRIGGERS = frozenset({"four", "skip", "mix", "splash", "allcourt"})

# Trigger tokens that are evaluated per scoring card. Every other trigger is a
# per-play attribute evaluated once after the scoring cards.
CARD_TRIGGERS = frozenset(
    {"s0", "s1", "s2", "s3", "odd", "even", "court", "kq"}
)


@dataclass(frozen=True)
class InformantEffect:
    """One informant effect that the score calculator can model.

    The effect codes mirror the calculator on
    https://silverniawiki.com/zh-hans/scarlet-gambit (``G.know`` in its page
    script); per-play hand containment is evaluated by the in-game hand-type
    rules.  ``trigger`` names the condition, ``effect`` is one of:

    - ``"c"``: add ``value`` 传闻 (chips) per satisfied trigger
    - ``"m"``: add ``value`` 可信度 (mult) per satisfied trigger
    - ``"x"``: multiply 可信度 by ``value`` per satisfied trigger
    - ``"again"``: trigger the card's effects one additional time
    - ``"cm"``: add ``value`` 传闻 and ``extra_value`` 可信度 per card trigger
    - ``"gc"`` / ``"gm"``: self-growing 传闻 / 可信度 addition.  Each trigger
      permanently adds ``value`` to the informant (until run end); every play
      applies ``value * (prior_triggers + current_trigger_count)`` to all hand
      types, even when the current hand does not meet the trigger condition.
    - ``"lc"``: add ``value`` 传闻 per level of the played hand type
    - ``"counter"``: adjust chips/mult/factor from run counters (see
      ``COUNTER_EFFECTS`` below)
    - ``"level_every"``: every ``value`` uses raises the target hand type level
    - ``"lucky"``: probability-based hand-type level up (expected value)
    - ``"seal_grant"``: random seal grant (requires card-seal state; excluded
      from the deterministic score, logged as a limitation)
    - ``"meta"``: money / hand-size / plays / other non-score effect
    - ``None``: the informant changes hand-classification rules

    "c"/"m"/"x"/"again" are the site's own effect codes, which keeps the
    translation easy to audit against the reference.
    """

    id: int
    name: str
    trigger: str
    effect: Union[str, None] = None
    value: Union[float, None] = None
    description: str = ""
    extra_value: float = 0

    @property
    def is_rule(self) -> bool:
        return self.trigger in RULE_TRIGGERS


@dataclass(frozen=True)
class InformantTrait:
    """An extra trait attached to an informant (at most one per informant).

    ``effect`` is one of:
    - ``"chips"``: add ``value`` 传闻 once per play;
    - ``"mult"``: add ``value`` 可信度 once per play;
    - ``"multiplier"``: multiply 可信度 by ``value`` once per play;
    - ``"cap"``: increase the informant slot cap (meta; HUD already shows it).
    """

    name: str
    effect: str
    value: float


INFORMANT_TRAITS: Mapping[str, InformantTrait] = {
    "恐惧": InformantTrait("恐惧", "chips", 50),
    "狡猾": InformantTrait("狡猾", "mult", 10),
    "愉悦": InformantTrait("愉悦", "multiplier", 1.5),
    "狂热": InformantTrait("狂热", "cap", 1),
}
# Short alias for callers that already know the context is informants.
TRAITS = INFORMANT_TRAITS


# Canonical order of the reference calculator's 39 informants.  The reference
# evaluates informants in page order, which is observable when several
# multipliers/additions interact, so resolve_informants() normalizes inputs to
# this order (followed by the extended whitelist entries below) before scoring.
REFERENCE_INFORMANTS: tuple[InformantEffect, ...] = (
    # 改牌型规则的
    InformantEffect(18, "宽容", "four", None, None,
                    "同族类型和连环类型可以由 4 张传闻组成"),
    InformantEffect(29, "跳跃", "skip", None, None,
                    "连环类型可以相隔一个点数组成"),
    InformantEffect(20, "同盟", "mix", None, None,
                    "月牙和蔷薇视为同一花色，雪花和羽毛视为同一花色"),
    InformantEffect(15, "辐射", "splash", None, None,
                    "每张打出的传闻都会被计分"),
    InformantEffect(31, "群像", "allcourt", None, None,
                    "所有传闻均视为人物传闻"),
    # 看牌型的
    InformantEffect(10, "孪生之冠", "pair", "c", 50,
                    "打出的传闻包含成对类型：+50 传闻"),
    InformantEffect(5, "双子之冠", "pair", "m", 8,
                    "打出的传闻包含成对类型：+8 可信度"),
    InformantEffect(12, "默契之冠", "two", "c", 60,
                    "打出的传闻包含双发类型：+60 传闻"),
    InformantEffect(7, "镜中之冠", "two", "m", 10,
                    "打出的传闻包含双发类型：+10 可信度"),
    InformantEffect(11, "三位之冠", "three", "c", 80,
                    "打出的传闻包含三方类型：+80 传闻"),
    InformantEffect(6, "众者之冠", "three", "m", 12,
                    "打出的传闻包含三方类型：+12 可信度"),
    InformantEffect(13, "承继之冠", "line", "c", 60,
                    "打出的传闻包含连环类型：+60 传闻"),
    InformantEffect(8, "流淌之冠", "line", "m", 12,
                    "打出的传闻包含连环类型：+12 可信度"),
    InformantEffect(30, "顺与从", "line", "x", 3,
                    "打出的传闻包含连环类型：×3 可信度"),
    InformantEffect(61, "笼络", "band", "gc", 50,
                    "若打出的传闻包含连环类型且有 3 张相同族色的传闻时，这名知情者获得 +50 传闻"),
    InformantEffect(14, "血亲之冠", "flush", "c", 60,
                    "打出的传闻包含同族类型：+60 传闻"),
    InformantEffect(9, "同乐之冠", "flush", "m", 10,
                    "打出的传闻包含同族类型：+10 可信度"),
    InformantEffect(19, "亲与爱", "flush", "x", 2,
                    "打出的传闻包含同族类型：×2 可信度"),
    # 看花色和点数的
    InformantEffect(1, "霜雪之冠", "s0", "m", 3,
                    "雪花花色传闻计分时：+3 可信度"),
    InformantEffect(4, "长风之冠", "s1", "m", 3,
                    "羽毛花色传闻计分时：+3 可信度"),
    InformantEffect(2, "血蔷之冠", "s2", "m", 3,
                    "蔷薇花色传闻计分时：+3 可信度"),
    InformantEffect(3, "金月之冠", "s3", "m", 3,
                    "月牙花色传闻计分时：+3 可信度"),
    InformantEffect(45, "偶合之冠", "even", "m", 4,
                    "偶数传闻（10、8、6、4、2）计分时：+4 可信度"),
    InformantEffect(46, "奇巧之冠", "odd", "c", 31,
                    "奇数传闻（A、9、7、5、3）计分时：+31 传闻"),
    InformantEffect(27, "偶数至上", "even", "again", None,
                    "计分时，打出的偶数传闻将额外触发 1 次"),
    InformantEffect(26, "奇数至上", "odd", "again", None,
                    "计分时，打出的奇数传闻将额外触发 1 次"),
    InformantEffect(32, "上流阶层", "court", "c", 30,
                    "计分时，人物传闻（J、Q、K）：+30 传闻"),
    InformantEffect(33, "首秀", "court", "m", 6,
                    "计分时，人物传闻：+6 可信度"),
    InformantEffect(34, "安可", "court", "again", None,
                    "计分时，人物传闻将额外触发 1 次"),
    InformantEffect(35, "加冕", "kq", "x", 2,
                    "计分时，K 与 Q：×2 可信度"),
    # 看张数和次数的
    InformantEffect(60, "互斥集", "apart", "c", 60,
                    "可计分传闻不少于 2 张且点数各不相同时：+60 传闻"),
    InformantEffect(62, "饱和集", "five", "m", 4,
                    "若打出的 5 张传闻均参与计分：+4 可信度"),
    InformantEffect(63, "二进之冠", "duo", "m", 15,
                    "若打出的传闻只有 2 张参与计分：+15 可信度"),
    InformantEffect(64, "弃子之冠", "off", "c", 20,
                    "计分时，每有 1 张不计分的传闻：+20 传闻"),
    InformantEffect(71, "稳定结构", "off2", "gm", 10,
                    "计分时，若恰好仅有 2 张传闻不参与计分，这名知情者获得 +10 可信度"),
    InformantEffect(51, "公信之冠", "sum", "m", 2,
                    "将当前牌型等级总和 ×2 增加至可信度"),
    InformantEffect(24, "节俭", "drop", "c", 25,
                    "每有 1 次剩余弃牌次数：+25 传闻"),
    InformantEffect(36, "穷途之冠", "keep", "m", 15,
                    "剩余弃牌次数大于等于 2 时：+15 可信度"),
    InformantEffect(42, "最后一战", "last", "x", 3,
                    "每回合最后一次出牌：×3 可信度"),
)

InformantRef = Union[InformantEffect, int, str]


@dataclass(frozen=True)
class KnownInformant:
    """A known informant from the public 72-informant catalog.

    ``effect`` is the scoring/runtime model (all 72 whitelist informants are
    modeled; some are pure meta/money effects or require run-level counters,
    which is still represented by an ``InformantEffect``).
    """

    id: int
    name: str
    description: str
    effect: Union[InformantEffect, None] = None


# Extended whitelist entries with their public descriptions.  Their scoring /
# runtime models are attached below by id.  The two Chaos-Insignia informants
# (37 混沌之冠 and 39 混沌召唤) are intentionally excluded: Chaos-Insignia cards
# have no rank or suit and break hand OCR.
_EXTENDED_KNOWN: tuple[KnownInformant, ...] = (
    KnownInformant(23, '苦修', '8 则线索回合结束时，若剩余弃牌次数大于等于3次，这名知情者获得x0.3可信度'),
    KnownInformant(58, '好事之徒', '8 则线索，内幕交换 10,000 古董币，知名度 5 级每在桌边服务中更换一次商品，这名知情者获得 / +20传闻 / x0.1可信度'),
    KnownInformant(66, '奸细', '8 则线索每摧毁一张人物传闻，该知情者获得x0.3可信度'),
    KnownInformant(56, '孤行之冠', '8 则线索每打出1张未被计分的传闻，这名知情者获得+4可信度'),
    KnownInformant(57, '独角之冠', '8 则线索若打出散证类型，为计分传闻添加随机印记效果 / （不覆盖当前已存在印记）'),
    KnownInformant(69, '全成就者', '8 则线索初始完整牌组中每有一种不同的印记传闻类型，这名知情者获得x0.3可信度'),
    KnownInformant(21, '交易', '7 则线索，内幕交换 10,000 古董币，知名度 1 级手牌上限-1，弃牌次数+3'),
    KnownInformant(38, '博爱', '7 则线索，红藤漫游 14 级每向牌组中添加1张传闻，这名知情者获得x0.2可信度'),
    KnownInformant(44, '蛰伏者', '7 则线索牌组中每有2张印记传闻 / x0.15可信度'),
    KnownInformant(47, '吞噬之冠', '7 则线索，内幕交换 10,000 古董币，知名度 2 级计分时，每打出1张印记传闻，移除该传闻的印记效果 / 这名知情者获得x0.1可信度'),
    KnownInformant(52, '偏爱之冠', '7 则线索每打出4次双发类型传闻，提升1次双发类型等级'),
    KnownInformant(16, '火漆收藏家', '6 则线索每使用1枚火漆印章，这名知情者获得x0.1可信度'),
    KnownInformant(22, '背叛者', '6 则线索每弃掉1张人物传闻，这名知情者获得+5传闻'),
    KnownInformant(43, '职业酒客', '6 则线索，红藤漫游 18 级本局每饮用过1瓶拉格汽水，回合结束时获得1则秘密线索'),
    KnownInformant(65, '强盗', '6 则线索每摧毁一张传闻，该知情者获得+20传闻'),
    KnownInformant(67, '刺客', '6 则线索当前牌组每比完整牌组少1张 / +10可信度'),
    KnownInformant(68, '投机者', '6 则线索每成功触发1次契机印记，这名知情者获得x0.2可信度'),
    KnownInformant(70, '守财奴', '6 则线索手牌上限+2，每回合出牌次数-1'),
    KnownInformant(41, '幸运之冠', '5 则线索有25%概率提升打出的传闻类型等级'),
    KnownInformant(59, '高等教育', '5 则线索打出的传闻类型每有1级，这名知情者 / +15传闻'),
    KnownInformant(53, '初衷之冠', '4 则线索，内幕交换 10,000 古董币，知名度 3 级若连续打出散证类型传闻，获得7则秘密线索'),
    KnownInformant(17, '白银生长', '6 则线索回合结束时获得4则秘密线索。'),
    KnownInformant(25, '平民史观', '5 则线索，红藤漫游 2 级若在一次弃牌中舍弃2张及以上的印记传闻，获得5则秘密线索'),
    KnownInformant(28, '节律之冠', '5 则线索若打出的传闻包含连环类型，这名知情者获得+15传闻'),
    KnownInformant(54, '双射之冠', '5 则线索打出的传闻包含成对类型，这名知情者获得+8可信度'),
    KnownInformant(55, '两面派', '5 则线索，内幕交换 10,000 古董币，知名度 4 级若1次出牌即获得胜利，这名知情者获得x0.1可信度 / 否则，获得3则秘密线索'),
    KnownInformant(72, '储君之冠', '5 则线索计分时，每有1张未强化的传闻 / +3传闻 / +2可信度'),
    KnownInformant(40, '同谋', '4 则线索每有1名知情者，这名知情者获得+3可信度'),
    KnownInformant(48, '特权', '4 则线索手牌上限+1'),
    KnownInformant(49, '挑剔', '4 则线索弃牌次数+1'),
    KnownInformant(50, '衔尾之冠', '4 则线索本回合内，每累计打出2张印记传闻 /  剩余弃牌次数+1'),
)


# Runtime/scoring specifications for the 31 informants outside the reference
# calculator's 39 modeled ones.  Values are (trigger, effect, value, extra_value).
_EXTENDED_SPECS: Mapping[int, tuple[str, str, Union[float, None], float]] = {
    # 苦修: rounds ended with 3+ Discards left -> 0.3 * count multiplier bonus.
    23: ("always", "counter", None, 0),
    # 好事之徒: per shop reroll -> +20 chips and 0.1 * count multiplier bonus.
    58: ("always", "counter", None, 0),
    # 奸细: per destroyed face card -> 0.3 * count multiplier bonus.
    66: ("always", "counter", None, 0),
    # 孤行之冠: gains +4 Integrity per unscored played card; the accumulated
    # bonus applies to every play.
    56: ("off", "gm", 4, 0),
    # 独角之冠: High Card grants random seals (seal state required).
    57: ("high_card", "seal_grant", None, 0),
    # 全成就者: per distinct seal type in the starting deck -> factor.
    69: ("always", "counter", None, 0),
    # 交易: hand -1, discards +3 (meta; HUD counts already reflect it).
    21: ("meta", "meta", None, 0),
    # 博爱: per card added to the deck -> 0.2 * count multiplier bonus.
    38: ("always", "counter", None, 0),
    # 蛰伏者: per 2 sealed cards in deck -> 0.15 * count multiplier bonus.
    44: ("always", "counter", None, 0),
    # 吞噬之冠: per devoured seal -> 0.1 * count multiplier bonus.
    47: ("always", "counter", None, 0),
    # 偏爱之冠: every 4 Two Pair plays raises Two Pair level by 1.
    52: ("two_pair_type", "level_every", 4, 0),
    # 火漆收藏家: per Wax Seal used -> 0.1 * count multiplier bonus.
    16: ("always", "counter", None, 0),
    # 背叛者: per discarded face card -> +5 chips each play.
    22: ("always", "counter", None, 0),
    # 职业酒客: +1 Insider Info per Lager drunk (money only).
    43: ("meta", "meta", None, 0),
    # 强盗: per destroyed card -> +20 chips each play.
    65: ("always", "counter", None, 0),
    # 刺客: per card missing from the 52-card deck -> +10 Integrity each play.
    67: ("always", "counter", None, 0),
    # 投机者: per Chance Insignia trigger -> 0.2 * count multiplier bonus.
    68: ("always", "counter", None, 0),
    # 守财奴: hand +2, Plays -1 (meta; HUD counts already reflect it).
    70: ("meta", "meta", None, 0),
    # 幸运之冠: 25% chance to raise played hand type level by 1 (expected value).
    41: ("always", "lucky", 0.25, 0),
    # 高等教育: +15 chips per level of the played hand type.
    59: ("always", "lc", 15, 0),
    # 初衷之冠: money for consecutive High Card plays.
    53: ("meta", "meta", None, 0),
    # 白银生长: +4 Insider Info at round end.
    17: ("meta", "meta", None, 0),
    # 平民史观: money when discarding 2+ sealed cards at once.
    25: ("meta", "meta", None, 0),
    # 节律之冠: gains +15 chips per Straight-containing play; the accumulated
    # bonus applies to every play.
    28: ("line", "gc", 15, 0),
    # 双射之冠: gains +8 Integrity per Pair-containing play; the accumulated
    # bonus applies to every play.
    54: ("pair", "gm", 8, 0),
    # 两面派: per one-Play round win -> 0.1 * count multiplier bonus.
    55: ("always", "counter", None, 0),
    # 储君之冠: +3 chips and +2 Integrity per scoring unenhanced card.
    72: ("plain", "cm", 3, 2),
    # 同谋: +3 Integrity per owned Informant.
    40: ("informants", "m", 3, 0),
    # 特权: hand +1 (meta; HUD counts already reflect it).
    48: ("meta", "meta", None, 0),
    # 挑剔: discards +1 (meta; HUD counts already reflect it).
    49: ("meta", "meta", None, 0),
    # 衔尾之冠: every 2 sealed cards played this round grants +1 discard (meta).
    50: ("meta", "meta", None, 0),
}

_EXTENDED_BY_ID: Mapping[int, KnownInformant] = {
    informant.id: informant for informant in _EXTENDED_KNOWN
}
if set(_EXTENDED_SPECS) != set(_EXTENDED_BY_ID):
    raise RuntimeError("extended informant specifications are incomplete")

EXTENDED_INFORMANTS: tuple[InformantEffect, ...] = tuple(
    InformantEffect(
        known.id,
        known.name,
        _EXTENDED_SPECS[known.id][0],
        _EXTENDED_SPECS[known.id][1],
        _EXTENDED_SPECS[known.id][2],
        known.description,
        _EXTENDED_SPECS[known.id][3],
    )
    for known in _EXTENDED_KNOWN
)

# All 70 modeled informants: the reference 39 first (preserving its scoring
# order), then the extended whitelist entries.
INFORMANTS: tuple[InformantEffect, ...] = (
    REFERENCE_INFORMANTS + EXTENDED_INFORMANTS
)

INFORMANT_BY_ID: Mapping[int, InformantEffect] = {
    informant.id: informant for informant in INFORMANTS
}
INFORMANT_BY_NAME: Mapping[str, InformantEffect] = {
    informant.name: informant for informant in INFORMANTS
}
_CATALOG_INDEX: Mapping[int, int] = {
    informant.id: index for index, informant in enumerate(INFORMANTS)
}

# Known informants intentionally excluded from modeling and from the shop
# purchase whitelist.  Their effects depend on Chaos-Insignia cards, which
# have no rank/suit and make hand OCR unreliable.
EXCLUDED_INFORMANTS: tuple[KnownInformant, ...] = (
    KnownInformant(37, '混沌之冠', '6 则线索牌组中每有1张混沌印记传闻 / +25传闻'),
    KnownInformant(39, '混沌召唤', '6 则线索回合开始时，增加1张混沌印记传闻到牌组中'),
)

UNMODELED_INFORMANTS: tuple[KnownInformant, ...] = ()


@dataclass(frozen=True)
class CounterEffect:
    """Run-counter-driven informant contribution per unit of its counter.

    ``mult_factor_per`` accumulates as a multiplier bonus
    (``1 + mult_factor_per * count``).  Fractional Integrity is kept during
    scoring; the final ``chips × Integrity`` product is floored.
    """

    id: int
    chips_per: float = 0
    mult_per: float = 0
    mult_factor_per: float = 0


# Counter units are informant-specific and documented with the state tracker:
# - 23 苦修: run rounds ended with >=3 Discards left
# - 58 好事之徒: run shop rerolls (including ones before acquisition)
# - 66 奸细: run face cards destroyed
# - 69 全成就者: distinct seal types in the starting deck
# - 38 博爱: cards added to the deck
# - 44 蛰伏者: pairs of sealed cards in the deck (manual counter)
# - 47 吞噬之冠: run seals devoured
# - 16 火漆收藏家: run Wax Seals used
# - 22 背叛者: run face cards discarded
# - 65 强盗: run cards destroyed
# - 67 刺客: cards missing from the full 52-card deck
# - 68 投机者: run Chance Insignia triggers
# - 55 两面派: run one-Play round wins
COUNTER_EFFECTS: Mapping[int, CounterEffect] = {
    23: CounterEffect(23, mult_factor_per=0.3),
    58: CounterEffect(58, chips_per=20, mult_factor_per=0.1),
    66: CounterEffect(66, mult_factor_per=0.3),
    69: CounterEffect(69, mult_factor_per=0.3),
    38: CounterEffect(38, mult_factor_per=0.2),
    44: CounterEffect(44, mult_factor_per=0.15),
    47: CounterEffect(47, mult_factor_per=0.1),
    16: CounterEffect(16, mult_factor_per=0.1),
    22: CounterEffect(22, chips_per=5),
    65: CounterEffect(65, chips_per=20),
    67: CounterEffect(67, mult_per=10),
    68: CounterEffect(68, mult_factor_per=0.2),
    55: CounterEffect(55, mult_factor_per=0.1),
}

# Modeled informant whitelist.  Chaos-Insignia informants 37/39 are excluded
# (see EXCLUDED_INFORMANTS); all other modeled entries are purchasable.
KNOWN_INFORMANTS: tuple[KnownInformant, ...] = tuple(
    KnownInformant(
        informant.id,
        informant.name,
        informant.description,
        informant,
    )
    for informant in INFORMANTS
) + UNMODELED_INFORMANTS

KNOWN_INFORMANT_BY_NAME: Mapping[str, KnownInformant] = {
    informant.name: informant for informant in KNOWN_INFORMANTS
}
KNOWN_INFORMANT_BY_ID: Mapping[int, KnownInformant] = {
    informant.id: informant for informant in KNOWN_INFORMANTS
}

_IGNORED_NAME_CHARS = frozenset(" \t\r\n●•·・,，.。:：;；()（）[]【】")


def _normalize_informant_text(text: str) -> str:
    return "".join(
        char for char in text if char not in _IGNORED_NAME_CHARS
    )


def match_informant_trait(text: str) -> Union[InformantTrait, None]:
    """Find the first trait name (恐惧/狡猾/愉悦/狂热) in OCR text."""
    cleaned = _normalize_informant_text(text)
    if not cleaned:
        return None
    hits = [
        (cleaned.find(name), trait)
        for name, trait in INFORMANT_TRAITS.items()
        if name in cleaned
    ]
    if not hits:
        return None
    return min(hits, key=lambda item: item[0])[1]


def resolve_informant_trait(
    ref: Union[InformantTrait, str],
) -> InformantTrait:
    """Resolve an exact trait name (or trait-like OCR text) to its model."""
    if isinstance(ref, InformantTrait):
        return ref
    if isinstance(ref, str):
        cleaned = _normalize_informant_text(ref)
        trait = INFORMANT_TRAITS.get(cleaned)
        if trait is not None:
            return trait
        trait = match_informant_trait(ref)
        if trait is not None:
            return trait
    raise KeyError(f"unknown informant trait: {ref!r}")


def _is_subsequence(needle: str, haystack: str) -> bool:
    iterator = iter(haystack)
    return all(char in iterator for char in needle)


def _edit_distance_at_most_one(left: str, right: str) -> bool:
    if abs(len(left) - len(right)) > 1:
        return False
    if left == right:
        return True
    if len(left) == len(right):
        return sum(
            a != b for a, b in zip(left, right)
        ) <= 1
    if len(left) > len(right):
        left, right = right, left
    # left is shorter by one: try skipping one character in right.
    i = j = 0
    skipped = False
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            i += 1
            j += 1
            continue
        if skipped:
            return False
        skipped = True
        j += 1
    return True


def match_known_informant(name: str) -> Union[KnownInformant, None]:
    """Match a shop name against the 72-informant whitelist.

    Tries, in order: exact normalized name, a unique catalog name contained in
    the OCR text, a unique near-subsequence match (handles OCR insertion noise
    such as ``顺从与从``), then a unique one-edit match (handles one dropped or
    misread character).  Ambiguous text returns None rather than buying a
    possibly wrong informant.
    """
    cleaned = _normalize_informant_text(name)
    if not cleaned:
        return None
    exact = KNOWN_INFORMANT_BY_NAME.get(cleaned)
    if exact is not None:
        return exact

    contained = {
        informant.id: informant
        for informant in KNOWN_INFORMANTS
        if informant.name in cleaned
    }
    if len(contained) == 1:
        return next(iter(contained.values()))
    if len(contained) > 1:
        return None

    subsequence = {
        informant.id: informant
        for informant in KNOWN_INFORMANTS
        if 0 < len(cleaned) - len(informant.name) <= 2
        and _is_subsequence(informant.name, cleaned)
    }
    if len(subsequence) == 1:
        return next(iter(subsequence.values()))
    if len(subsequence) > 1:
        return None

    one_edit = {
        informant.id: informant
        for informant in KNOWN_INFORMANTS
        if _edit_distance_at_most_one(cleaned, informant.name)
    }
    if len(one_edit) == 1:
        return next(iter(one_edit.values()))
    return None


def is_known_informant(name: str) -> bool:
    return match_known_informant(name) is not None


def resolve_informant(ref: InformantRef) -> InformantEffect:
    """Resolve an id, ``k<id>`` string, or Chinese informant name."""
    if isinstance(ref, InformantEffect):
        return ref
    if isinstance(ref, int) and not isinstance(ref, bool):
        try:
            return INFORMANT_BY_ID[ref]
        except KeyError as exc:
            raise KeyError(f"unknown informant id: {ref}") from exc
    if isinstance(ref, str):
        text = ref.strip()
        try:
            return resolve_informant(int(text))
        except ValueError:
            pass
        if text[:1].lower() == "k" and text[1:].isdigit():
            return resolve_informant(int(text[1:]))
        try:
            return INFORMANT_BY_NAME[text]
        except KeyError as exc:
            raise KeyError(f"unknown informant: {ref!r}") from exc
    raise TypeError(f"unsupported informant reference: {ref!r}")


def resolve_informants(
    refs: Iterable[InformantRef],
) -> tuple[InformantEffect, ...]:
    """Normalize informants, de-duplicate them, and sort to catalog order.

    The reference calculator iterates informants in its fixed page order,
    regardless of the order in which checkboxes were ticked.  Sorting here
    keeps ``ScoringContext`` results reproducible and aligned with it.
    """
    resolved: dict[int, InformantEffect] = {}
    custom_order: list[InformantEffect] = []
    for ref in refs:
        informant = resolve_informant(ref)
        if informant.id in resolved:
            continue
        resolved[informant.id] = informant
        if informant.id not in _CATALOG_INDEX:
            custom_order.append(informant)

    catalog_part = sorted(
        (informant for informant in resolved.values()
         if informant.id in _CATALOG_INDEX),
        key=lambda informant: _CATALOG_INDEX[informant.id],
    )
    return tuple(catalog_part) + tuple(custom_order)
