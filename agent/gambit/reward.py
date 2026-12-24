from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

Box = tuple[int, int, int, int]


class RewardMode(str, Enum):
    NONE = "none"
    ONE = "one"
    MAX = "max"


@dataclass(frozen=True)
class RewardState:
    success: bool
    free_time: Optional[int]
    free_time_cap: Optional[int]
    selected: Optional[int]
    max_selected: Optional[int]
    cost: Optional[int]
    claim_box: Optional[Box] = None
    skip_box: Optional[Box] = None
    retry_box: Optional[Box] = None
    exit_box: Optional[Box] = None


@dataclass(frozen=True)
class RewardDecision:
    claim_count: int
    reason: str


def choose_claim_count(
    state: RewardState,
    mode: RewardMode | str,
) -> RewardDecision:
    """Choose how many contention-reward units to claim."""
    try:
        mode = RewardMode(mode)
    except ValueError:
        mode = RewardMode.ONE

    if not state.success:
        return RewardDecision(0, "不是整局成功，不领取竞秘奖励")
    if mode is RewardMode.NONE:
        return RewardDecision(0, "配置为不领取竞秘奖励")
    if (
        state.free_time is None
        or state.selected is None
        or state.max_selected is None
        or state.max_selected <= 0
    ):
        return RewardDecision(0, "竞秘奖励数量或空闲行程未识别，跳过领取")

    unit_cost = 5
    if state.cost is not None and state.selected > 0:
        if state.cost > 0 and state.cost % state.selected == 0:
            unit_cost = state.cost // state.selected
        elif state.cost == 0:
            unit_cost = 0
    if unit_cost <= 0:
        return RewardDecision(0, "竞秘奖励消耗无法确定，跳过领取")

    demanded = 1 if mode is RewardMode.ONE else state.max_selected
    affordable = state.free_time // unit_cost
    count = min(demanded, state.max_selected, affordable)
    if count <= 0:
        return RewardDecision(
            0,
            f"空闲行程不足（{state.free_time}，每份消耗 {unit_cost}）",
        )
    return RewardDecision(
        count,
        f"选择领取 {count} 份，预计消耗 {count * unit_cost} 空闲行程",
    )
