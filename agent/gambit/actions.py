from __future__ import annotations

import json
import time
from typing import Any, Optional

from maa.context import Context
from maa.custom_action import CustomAction

from .informants import match_known_informant
from .models import RecognitionError
from .planner import ActionKind, choose_action
from .recognizer import (
    CARD_CLICK_Y,
    HandState,
    Recognizer,
    OcrHit,
    OVERTIME_PLAY_EXPECTED,
    OVERTIME_SETTLE_EXPECTED,
    REWARD_CANCEL_EXPECTED,
    REWARD_EXIT_EXPECTED,
    REWARD_RETRY_EXPECTED,
    TemplateHit,
    box_center,
    box_xywh,
)
from .reward import RewardDecision, RewardMode, RewardState, choose_claim_count
from .run_state import RunScoringState, run_state
from .shop import (
    DEFAULT_SHOP_REROLL_THRESHOLD,
    ShopState,
    ShopItemKind,
    plan_shop_purchases,
    should_reroll_shop,
)


RUN_RESULT_CONTINUE = (640, 600)
REWARD_MINUS = (530, 350)
REWARD_PLUS = (760, 350)
MAX_SHOP_REROLLS = 30


def _screencap(controller: Any) -> Any:
    job = controller.post_screencap()
    job.wait()
    image = job.get()
    if image is None:
        raise RuntimeError("截图失败")
    return image


def _click(controller: Any, x: int, y: int) -> None:
    job = controller.post_click(int(x), int(y))
    job.wait()
    if not job.status.succeeded:
        raise RuntimeError(f"点击失败: ({x}, {y})")


def _make_recognizer(context: Context) -> Recognizer:
    def ocr(image: Any, roi: Any, expected: str, only_rec: bool = False) -> list[OcrHit]:
        detail = context.run_recognition(
            "GambitOcrHelper",
            image,
            pipeline_override={
                "GambitOcrHelper": {
                    "roi": list(roi),
                    "expected": [expected],
                    "only_rec": only_rec,
                }
            },
        )
        if detail is None or not detail.hit:
            return []
        results = detail.filtered_results
        if not results and detail.best_result is not None:
            results = [detail.best_result]
        return [
            OcrHit(
                text=str(result.text),
                box=box_xywh(result.box),
                score=float(result.score),
            )
            for result in results
            if result is not None
        ]

    def match(
        image: Any, template: str, roi: Any, threshold: float
    ) -> TemplateHit | None:
        detail = context.run_recognition(
            "GambitTemplateHelper",
            image,
            pipeline_override={
                "GambitTemplateHelper": {
                    "template": template,
                    "roi": list(roi),
                    "threshold": threshold,
                }
            },
        )
        if detail is None or not detail.hit or detail.best_result is None:
            return None
        return TemplateHit(
            box=box_xywh(detail.best_result.box),
            score=float(detail.best_result.score),
        )

    return Recognizer(ocr=ocr, match=match)


def _node_custom_param(
    context: Context,
    node_name: str,
    default: dict[str, Any],
) -> dict[str, Any]:
    """Read a config value that the interface overrides on a helper node."""
    data = context.get_node_data(node_name)
    if not isinstance(data, dict):
        return dict(default)
    action = data.get("action")
    if not isinstance(action, dict):
        return dict(default)
    param = action.get("param")
    custom = param.get("custom_action_param") if isinstance(param, dict) else None
    if not isinstance(custom, dict):
        return dict(default)
    merged = dict(default)
    merged.update(custom)
    return merged


def _read_run_options(context: Context) -> tuple[int, RewardMode]:
    limit = _node_custom_param(
        context, "GambitRunLimitOption", {"max_runs": 1}
    )
    try:
        max_runs = max(1, int(limit.get("max_runs", 1)))
    except (TypeError, ValueError):
        max_runs = 1
    reward = _node_custom_param(
        context, "GambitRewardOption", {"mode": RewardMode.ONE.value}
    )
    try:
        mode = RewardMode(str(reward.get("mode", RewardMode.ONE.value)))
    except ValueError:
        mode = RewardMode.ONE
    return max_runs, mode


def _run_index(context: Context) -> int:
    # GambitReward counts a run that was already finished before this task
    # started at the reward screen; GambitRunResult counts normal runs.
    total = context.get_hit_count("GambitRunResult")
    total += context.get_hit_count("GambitReward")
    return max(1, int(total))


def _dismiss_supplement(controller: Any, recognizer: Recognizer) -> bool:
    image = _screencap(controller)
    cancel_box = recognizer.find_text_box(image, REWARD_CANCEL_EXPECTED)
    if cancel_box is None:
        return False
    print("[gambit] reward: 空闲行程不足/补充提示，点击取消，不购买", flush=True)
    _click(controller, *box_center(cancel_box))
    time.sleep(0.4)
    return True


def _read_reward_state_retry(
    controller: Any,
    recognizer: Recognizer,
    timeout: float = 8.0,
) -> RewardState:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        image = _screencap(controller)
        if recognizer.is_reward_screen(image):
            return recognizer.read_reward_state(image)
        time.sleep(0.25)
    raise RuntimeError("竞秘奖励界面读取超时")


def _set_reward_quantity(
    controller: Any,
    recognizer: Recognizer,
    target: int,
    state: RewardState,
) -> bool:
    """Use the visible -/+ buttons to select an exact number of rewards."""
    current = state.selected
    maximum = state.max_selected
    if current is None or maximum is None:
        return False
    if target < 1 or target > maximum:
        return False
    attempts = 0
    max_attempts = abs(target - current) + 4
    while current != target and attempts < max_attempts:
        point = REWARD_MINUS if target < current else REWARD_PLUS
        _click(controller, *point)
        time.sleep(0.3)
        updated = _read_reward_state_retry(controller, recognizer)
        if updated.selected is None:
            return False
        if target < current and updated.selected > current:
            return False
        if target > current and updated.selected < current:
            return False
        current = updated.selected
        attempts += 1
    if current == target:
        print(f"[gambit] reward: 已把领取数量调整为 {target}/{maximum}", flush=True)
        return True
    print(
        f"[gambit] reward: 数量调整失败，当前 {current}/{maximum}，目标 {target}",
        flush=True,
    )
    return False


def _wait_run_result_outcome(
    controller: Any,
    recognizer: Recognizer,
    timeout: float = 20.0,
) -> str:
    """Wait after clicking the full-run result blank area."""
    deadline = time.monotonic() + timeout
    last_click = time.monotonic()
    while time.monotonic() < deadline:
        time.sleep(0.35)
        image = _screencap(controller)
        if recognizer.is_reward_screen(image):
            return "reward"
        if recognizer.is_post_run_screen(image):
            return "post"
        if recognizer.is_lobby_screen(image):
            return "lobby"
        if recognizer.is_supplement_popup(image):
            _dismiss_supplement(controller, recognizer)
            continue
        if (
            recognizer.is_run_result(image)
            and time.monotonic() - last_click > 2.0
        ):
            print("[gambit] run: 结算页仍在，再次点击空白处继续", flush=True)
            _click(controller, *RUN_RESULT_CONTINUE)
            last_click = time.monotonic()
    raise RuntimeError("整局结算后未进入竞秘奖励或下一步界面")


def _wait_reward_outcome(
    controller: Any,
    recognizer: Recognizer,
    timeout: float = 20.0,
) -> str:
    """Wait after clicking claim or skip on the reward screen."""
    deadline = time.monotonic() + timeout
    reward_still_since: Optional[float] = None
    while time.monotonic() < deadline:
        time.sleep(0.35)
        image = _screencap(controller)
        if recognizer.is_supplement_popup(image):
            _dismiss_supplement(controller, recognizer)
            continue
        if recognizer.is_post_run_screen(image):
            return "post"
        if recognizer.is_lobby_screen(image):
            return "lobby"
        if recognizer.is_reward_screen(image):
            if reward_still_since is None:
                reward_still_since = time.monotonic()
            elif time.monotonic() - reward_still_since > 5.0:
                state = recognizer.read_reward_state(image)
                if state.skip_box is not None:
                    print("[gambit] reward: 领取动作后仍停留在奖励界面，点击跳过", flush=True)
                    _click(controller, *box_center(state.skip_box))
                    reward_still_since = time.monotonic()
        else:
            reward_still_since = None
    raise RuntimeError("奖励领取/跳过后未进入下一步界面")


def _handle_reward_screen(
    controller: Any,
    recognizer: Recognizer,
    mode: RewardMode,
    more_runs: bool,
    run_success: bool,
) -> str:
    state = _read_reward_state_retry(controller, recognizer)
    print(
        "[gambit] reward: "
        f"success={state.success} free_time={state.free_time}/{state.free_time_cap} "
        f"selected={state.selected}/{state.max_selected} cost={state.cost}",
        flush=True,
    )
    decision = choose_claim_count(state, mode)
    if not run_success:
        decision = RewardDecision(0, "整局结果不是成功，不领取竞秘奖励")
    print(
        f"[gambit] reward: mode={mode.value} run_success={run_success} -> {decision.reason}",
        flush=True,
    )

    claimed = False
    target = decision.claim_count
    if target > 0:
        if _set_reward_quantity(controller, recognizer, target, state):
            updated = _read_reward_state_retry(controller, recognizer)
            if (
                updated.success
                and updated.selected == target
                and updated.claim_box is not None
                and updated.cost is not None
                and updated.free_time is not None
                and updated.cost <= updated.free_time
            ):
                print(
                    f"[gambit] reward: 点击领取奖励 {target} 份（消耗 {updated.cost}）",
                    flush=True,
                )
                _click(controller, *box_center(updated.claim_box))
                claimed = True
            else:
                print(
                    "[gambit] reward: 领取数量/余额校验未通过，改为跳过",
                    flush=True,
                )
        else:
            print("[gambit] reward: 无法设置领取数量，改为跳过", flush=True)

    if not claimed:
        if state.skip_box is not None:
            print("[gambit] reward: 点击跳过", flush=True)
            _click(controller, *box_center(state.skip_box))
        elif state.retry_box is not None and more_runs:
            print("[gambit] reward: 无跳过按钮，点击重新挑战继续", flush=True)
            _click(controller, *box_center(state.retry_box))
            return "restarted"
        elif state.exit_box is not None:
            print("[gambit] reward: 无跳过按钮，点击退出", flush=True)
            _click(controller, *box_center(state.exit_box))
            return "exited"
        elif state.retry_box is not None:
            print("[gambit] reward: 无跳过/退出按钮，停止在结算页", flush=True)
            return "post"
        else:
            raise RuntimeError("竞秘奖励界面未找到跳过/重新挑战/退出按钮")

    return _wait_reward_outcome(controller, recognizer)


def _finish_after_outcome(
    context: Context,
    controller: Any,
    recognizer: Recognizer,
    outcome: str,
    more_runs: bool,
    node_name: str,
) -> None:
    if outcome == "post":
        image = _screencap(controller)
        retry_box = recognizer.find_text_box(image, REWARD_RETRY_EXPECTED)
        exit_box = recognizer.find_text_box(image, REWARD_EXIT_EXPECTED)
        if more_runs:
            if retry_box is not None:
                print("[gambit] run: 点击重新挑战，继续下一局", flush=True)
                _click(controller, *box_center(retry_box))
                time.sleep(0.4)
            elif exit_box is not None:
                print("[gambit] run: 无重新挑战，点击退出后重新进入", flush=True)
                _click(controller, *box_center(exit_box))
                time.sleep(0.4)
            else:
                print("[gambit] run: 未找到重新挑战/退出按钮，直接重新进入", flush=True)
        else:
            if exit_box is not None:
                print("[gambit] run: 达到局数上限，点击退出", flush=True)
                _click(controller, *box_center(exit_box))
                time.sleep(0.4)
            else:
                print("[gambit] run: 达到局数上限，无可点的退出按钮，停止", flush=True)

    if more_runs:
        print("[gambit] run: 继续下一局", flush=True)
        context.override_next(node_name, ["GambitEntry"])
    else:
        print("[gambit] run: 已达到配置局数，结束任务", flush=True)
        context.override_next(node_name, [])


def run_after_run(context: Context) -> None:
    controller = context.tasker.controller
    recognizer = _make_recognizer(context)
    # The run is over; the next run starts without previous purchases.
    run_state(context).reset()
    max_runs, mode = _read_run_options(context)
    run_index = _run_index(context)
    more_runs = run_index < max_runs

    image = _screencap(controller)
    success = recognizer.is_run_success(image)
    print(
        f"[gambit] run: 完成第 {run_index}/{max_runs} 局，"
        f"{'成功' if success else '失败'}；奖励策略={mode.value}",
        flush=True,
    )
    _click(controller, *RUN_RESULT_CONTINUE)
    screen = _wait_run_result_outcome(controller, recognizer)
    print(f"[gambit] run: 结算后的界面={screen}", flush=True)

    if screen == "reward":
        outcome = _handle_reward_screen(
            controller, recognizer, mode, more_runs, success
        )
    else:
        outcome = screen
    print(f"[gambit] run: 奖励/结算后续界面={outcome}", flush=True)

    _finish_after_outcome(
        context,
        controller,
        recognizer,
        outcome,
        more_runs,
        "GambitRunResult",
    )


def run_reward_resume(context: Context) -> None:
    controller = context.tasker.controller
    recognizer = _make_recognizer(context)
    run_state(context).reset()
    max_runs, mode = _read_run_options(context)
    run_index = _run_index(context)
    more_runs = run_index < max_runs
    image = _screencap(controller)
    run_success = recognizer.is_run_success(image)
    print(
        f"[gambit] reward: 从奖励界面恢复第 {run_index}/{max_runs} 局"
        f"（{'成功' if run_success else '失败'}），策略={mode.value}",
        flush=True,
    )
    outcome = _handle_reward_screen(
        controller, recognizer, mode, more_runs, run_success
    )
    print(f"[gambit] reward: 奖励/结算后续界面={outcome}", flush=True)
    _finish_after_outcome(
        context,
        controller,
        recognizer,
        outcome,
        more_runs,
        "GambitReward",
    )


def _param_bool(argv: Any, key: str, default: bool = False) -> bool:
    param = getattr(argv, "custom_action_param", None)
    if isinstance(param, str):
        try:
            param = json.loads(param)
        except json.JSONDecodeError:
            param = None
    if not isinstance(param, dict):
        return default
    value = param.get(key, default)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "是", "游玩"}
    return bool(value)


def _wait_after_overtime_choice(
    controller: Any,
    recognizer: Recognizer,
    play: bool,
    timeout: float = 25.0,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.35)
        image = _screencap(controller)
        if play:
            if (
                recognizer.is_shop_screen(image)
                or recognizer.is_round_started(image)
                or recognizer.is_hand_ready(image)
                or recognizer.is_run_result(image)
                or recognizer.is_reward_screen(image)
                or recognizer.is_post_run_screen(image)
                or recognizer.is_lobby_screen(image)
            ):
                return
        else:
            if (
                recognizer.is_run_result(image)
                or recognizer.is_reward_screen(image)
                or recognizer.is_post_run_screen(image)
                or recognizer.is_lobby_screen(image)
            ):
                return
    raise RuntimeError("选择红藤尽头/结算后未进入可识别的下一界面")


def run_overtime_choice(context: Context, play: bool) -> None:
    controller = context.tasker.controller
    recognizer = _make_recognizer(context)
    image = _screencap(controller)
    play_box = recognizer.find_text_box(image, OVERTIME_PLAY_EXPECTED)
    settle_box = recognizer.find_text_box(image, OVERTIME_SETTLE_EXPECTED)
    if play:
        if play_box is None:
            raise RuntimeError("回合结算界面未找到「红藤尽头」按钮")
        print("[gambit] overtime: 选择游玩红藤尽头", flush=True)
        _click(controller, *box_center(play_box))
    else:
        if settle_box is None:
            raise RuntimeError("回合结算界面未找到「结算」按钮")
        print("[gambit] overtime: 选择结算，不游玩红藤尽头", flush=True)
        _click(controller, *box_center(settle_box))
    _wait_after_overtime_choice(controller, recognizer, play)
    context.override_next("GambitOvertimeChoice", ["GambitEntry"])


def _click_card(controller: Any, index: int, hand_state: HandState) -> None:
    x = hand_state.click_x(index)
    _click(controller, x, CARD_CLICK_Y)
    time.sleep(0.12)


def _read_playable_hand(
    controller: Any,
    recognizer: Recognizer,
    timeout: float = 10.0,
):
    """Wait for a settled, readable hand before deciding an action.

    Buttons can become visible while cards are still being dealt/refilled.
    Rank OCR on such a frame can transiently fail or read a wrong value, so
    retry on fresh frames and clear any selection once a frame is readable.
    Returns ``None`` as the hand state if the round result appeared first.
    """
    deadline = time.monotonic() + timeout
    last_error: Optional[BaseException] = None
    while time.monotonic() < deadline:
        image = _screencap(controller)
        if recognizer.is_round_result(image):
            return image, None, None
        if recognizer.is_scoring_overlay(image):
            time.sleep(0.3)
            continue
        try:
            hud = recognizer.read_hud(image)
            reset_box = recognizer.read_reset_box(image)
            if reset_box is not None:
                _click(controller, *box_center(reset_box))
                time.sleep(0.25)
                image = _screencap(controller)
                if recognizer.is_round_result(image):
                    return image, None, None
                if recognizer.is_scoring_overlay(image):
                    time.sleep(0.3)
                    continue
                hud = recognizer.read_hud(image)
            hand = recognizer.read_hand_state(image, hud)
            return image, hud, hand
        except RecognitionError as exc:
            last_error = exc
            time.sleep(0.3)
    if last_error is not None:
        raise last_error
    raise RuntimeError("等待可识别手牌超时")


def _wait_for_action(
    controller: Any,
    recognizer: Recognizer,
    kind: ActionKind,
    plays_before: int,
    discards_before: int,
    hand_count: int,
    # Informant/score presentation can run much longer than the normal hand
    # animation (observed >15s with five informants). Keep waiting for either
    # the result screen or a settled hand instead of treating a slow score
    # animation as a play failure.
    timeout: float = 45.0,
) -> bool:
    deadline = time.monotonic() + timeout
    ready_streak = 0
    while time.monotonic() < deadline:
        time.sleep(0.3)
        image = _screencap(controller)
        if recognizer.is_round_result(image):
            time.sleep(0.35)
            return True
        if recognizer.is_scoring_overlay(image):
            # A play score animation overlays the hand; its buttons/cards may
            # still be partially visible, so do not start the next hand step
            # until the animation has finished.
            ready_streak = 0
            continue
        if kind is ActionKind.PLAY:
            count = recognizer.read_play_count(image)
            before = plays_before
        else:
            count = recognizer.read_discard_count(image)
            before = discards_before
        if count is not None and count < before:
            # The count may decrement before the card animation finishes. Do
            # not let the pipeline start another action while cards are still
            # moving or absent.
            if recognizer.hand_ranks_readable(image, hand_count):
                ready_streak += 1
                if ready_streak >= 2:
                    time.sleep(0.35)
                    return True
            else:
                ready_streak = 0
        else:
            ready_streak = 0
    return False


def run_hand_step(context: Context) -> None:
    controller = context.tasker.controller
    recognizer = _make_recognizer(context)

    image, hud, hand_state = _read_playable_hand(controller, recognizer)
    if hud is None or hand_state is None:
        return
    cards = list(hand_state.cards)
    state = run_state(context)
    # A fresh run starts at round 1 with no informants.  This also clears
    # stale tracking if a previous task was interrupted in the same process.
    if hud.round_index == 1 and hud.informants == 0 and hud.plays_left == 4:
        state.reset()
    state.sync_hud(hud)
    decision = choose_action(hud, cards, context=state.scoring_context())
    evaluation_text = ""
    if decision.evaluation is not None:
        evaluation_text = (
            f" hand_score={decision.evaluation.score}"
            f" hand_type={decision.evaluation.hand_name}"
        )

    print(
        "[gambit] "
        f"round={hud.round_index}/{hud.round_total} "
        f"score={hud.current_score}/{hud.target_score} "
        f"plays={hud.plays_left} discards={hud.discards_left} "
        f"info={hud.insider_info} informants={hud.informants}/{hud.informant_cap} "
        f"seals={hud.seals}/{hud.seal_cap} "
        f"hand={[str(card) for card in cards]} "
        f"decision={decision.kind.value} indices={decision.card_indices}"
        f"{evaluation_text} scoring=[{state.describe()}] "
        f"reason={decision.reason}",
        flush=True,
    )
    tracked_informants = len(state.informants)
    if tracked_informants != hud.informants:
        print(
            f"[gambit] scoring: 界面显示 {hud.informants} 名知情者，"
            f"本次仅按已记录的 {tracked_informants} 名计分"
            "（记录数只统计本次任务在商店购买并成功识别效果的知情者；"
            "任务开始前已持有或从局中开始时，手牌界面只显示数量，"
            "无法读取名字/效果，会被忽略）。",
            flush=True,
        )
    if hud.seals > 0:
        print(
            "[gambit] scoring: 当前有火漆印章，印记与知情者附带的特质尚未自动计入，"
            "实际得分可能更高。",
            flush=True,
        )
    if (
        not state.warned_seal_grant
        and any(
            info.effect == "seal_grant"
            for info in state.informants.values()
        )
    ):
        print(
            "[gambit] scoring: 独角之冠的随机印记结果需要卡牌印记状态，"
            "未纳入确定性估值。",
            flush=True,
        )
        state.warned_seal_grant = True

    if decision.kind is ActionKind.PLAY and decision.evaluation is not None:
        print(
            f"[gambit] scoring formula: {decision.evaluation.formula}",
            flush=True,
        )

    if decision.kind is ActionKind.STOP:
        raise RuntimeError("没有可执行的出牌/弃牌动作")

    for index in decision.card_indices:
        _click_card(controller, index, hand_state)
    time.sleep(0.2)

    if decision.kind is ActionKind.PLAY:
        assert hud.play_box is not None
        before = hud.plays_left
        _click(controller, *box_center(hud.play_box))
        if not _wait_for_action(
            controller,
            recognizer,
            decision.kind,
            before,
            hud.discards_left,
            hand_state.card_count,
        ):
            raise RuntimeError("点击出牌后未检测到出牌次数减少或回合结束")
        state.record_play(decision.evaluation)
    else:
        assert hud.discard_box is not None
        before = hud.discards_left
        _click(controller, *box_center(hud.discard_box))
        if not _wait_for_action(
            controller,
            recognizer,
            decision.kind,
            hud.plays_left,
            before,
            hand_state.card_count,
        ):
            raise RuntimeError("点击弃牌后未检测到弃牌次数减少或回合结束")
        state.record_discard(
            [cards[index] for index in decision.card_indices]
        )


def _wait_for_purchase(
    controller: Any,
    recognizer: Recognizer,
    clues_before: int,
    item_index: int,
    timeout: float = 10.0,
) -> ShopState:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.3)
        image = _screencap(controller)
        try:
            state = recognizer.read_shop_state(image)
        except Exception:
            continue
        if state.clues >= clues_before:
            continue
        item = next((it for it in state.items if it.index == item_index), None)
        if item is None or not item.available:
            time.sleep(0.3)
            return state
    raise RuntimeError("点击购买后未检测到秘密线索减少或商品售出")


def _buy_current_shop(
    controller: Any,
    recognizer: Recognizer,
    scoring_state: Optional[RunScoringState] = None,
) -> int:
    if scoring_state is None:
        scoring_state = RunScoringState()
    purchases = 0
    for _ in range(4):
        state = _read_shop_state_retry(controller, recognizer)
        decision = plan_shop_purchases(state)
        if not decision.item_indices:
            print(
                f"[gambit] shop: 无符合条件的可购买商品 ({decision.reason})",
                flush=True,
            )
            break
        item = state.items[decision.item_indices[0]]
        if not item.available or item.buy_box is None or item.price is None:
            break
        print(
            f"[gambit] shop: 购买 {item.name} ({item.kind.value}) "
            f"价格={item.price} 线索={state.clues}",
            flush=True,
        )
        _click(controller, *box_center(item.buy_box))
        _wait_for_purchase(controller, recognizer, state.clues, item.index)
        tracked = scoring_state.record_purchase(item)
        if tracked is not None:
            print(f"[gambit] scoring: 记录本次购买 {tracked}", flush=True)
        else:
            known = (
                match_known_informant(item.name)
                if item.kind is ShopItemKind.INFORMANT
                else None
            )
            if known is not None:
                print(
                    f"[gambit] scoring: 已购买知情者 {known.name}，"
                    "但计分器尚未建模其效果，暂不计入出牌估值",
                    flush=True,
                )
            else:
                print(
                    f"[gambit] scoring: 未识别的计分道具 {item.name!r}"
                    f"（{item.kind.value}），暂不计入出牌估值",
                    flush=True,
                )
        purchases += 1
    return purchases


def _wait_for_reroll(
    controller: Any,
    recognizer: Recognizer,
    clues_before: int,
    timeout: float = 10.0,
) -> Optional[ShopState]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.35)
        image = _screencap(controller)
        try:
            state = recognizer.read_shop_state(image)
        except Exception:
            continue
        if state.clues < clues_before:
            return state
    return None


def _wait_for_shop_exit(
    controller: Any,
    recognizer: Recognizer,
    timeout: float = 15.0,
) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.4)
        image = _screencap(controller)
        if not recognizer.is_shop_screen(image):
            time.sleep(0.3)
            if not recognizer.is_shop_screen(_screencap(controller)):
                return True
    return False


def _read_shop_state_retry(
    controller: Any,
    recognizer: Recognizer,
    timeout: float = 10.0,
) -> ShopState:
    """Wait out short shop purchase/transition flashes.

    A purchase can briefly blank the shop title while the UI updates. Do not
    treat a single missed title frame as having left the shop.
    """
    deadline = time.monotonic() + timeout
    last_error: Optional[BaseException] = None
    while time.monotonic() < deadline:
        image = _screencap(controller)
        try:
            return recognizer.read_shop_state(image)
        except RecognitionError as exc:
            last_error = exc
            time.sleep(0.3)
    if last_error is not None:
        raise last_error
    raise RuntimeError("读取商店状态超时")


def run_continue_to_shop(context: Context) -> None:
    controller = context.tasker.controller
    recognizer = _make_recognizer(context)
    image = _screencap(controller)
    if recognizer.is_shop_screen(image) or recognizer.is_run_result(image):
        return

    # The round result overlay advances when clicking a blank area.
    _click(controller, 640, 600)
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        time.sleep(0.4)
        image = _screencap(controller)
        if recognizer.is_shop_screen(image) or recognizer.is_run_result(image):
            return
    raise RuntimeError("未能从回合结算进入桌边服务或整局结算")


def run_shop_step(context: Context) -> None:
    controller = context.tasker.controller
    recognizer = _make_recognizer(context)
    scoring_state = run_state(context)
    # A shop only appears after a winning round; apply end-of-round growth
    # before the next round's first play is valued.
    scoring_state.record_round_end()
    state = _read_shop_state_retry(controller, recognizer)
    print(
        "[gambit] shop "
        f"clues={state.clues} informants={state.informants}/{state.informant_cap} "
        f"seals={state.seals}/{state.seal_cap} "
        f"scoring=[{scoring_state.describe()}] "
        f"items={[(it.name, it.kind.value, it.price, it.available) for it in state.items]}",
        flush=True,
    )

    rerolls = 0
    while True:
        _buy_current_shop(controller, recognizer, scoring_state)
        state = _read_shop_state_retry(controller, recognizer)
        if not should_reroll_shop(
            state, DEFAULT_SHOP_REROLL_THRESHOLD
        ):
            if state.clues <= DEFAULT_SHOP_REROLL_THRESHOLD:
                print(
                    f"[gambit] shop: 线索={state.clues} 不大于 "
                    f"{DEFAULT_SHOP_REROLL_THRESHOLD}，不再刷新",
                    flush=True,
                )
            elif state.reroll_box is None:
                print(
                    "[gambit] shop: 未识别「更换」按钮，不再刷新",
                    flush=True,
                )
            elif state.reroll_price is None:
                print(
                    "[gambit] shop: 未识别刷新价格，不再刷新",
                    flush=True,
                )
            else:
                print(
                    f"[gambit] shop: 刷新价格={state.reroll_price} "
                    f"高于/等于线索={state.clues}，不再刷新",
                    flush=True,
                )
            break
        if rerolls >= MAX_SHOP_REROLLS:
            print(
                f"[gambit] shop: 已达到单店刷新上限 {MAX_SHOP_REROLLS} 次",
                flush=True,
            )
            break
        clues_before = state.clues
        print(
            f"[gambit] shop: 线索={clues_before} > "
            f"{DEFAULT_SHOP_REROLL_THRESHOLD}，刷新商品 "
            f"价格={state.reroll_price} 第 {rerolls + 1} 次",
            flush=True,
        )
        _click(controller, *box_center(state.reroll_box))
        refreshed = _wait_for_reroll(
            controller, recognizer, clues_before
        )
        if refreshed is None:
            print(
                "[gambit] shop: 刷新未被确认（线索未减少），停止继续刷新",
                flush=True,
            )
            break
        rerolls += 1
        scoring_state.record_reroll()
        print(
            f"[gambit] shop: 刷新完成，线索={refreshed.clues}",
            flush=True,
        )

    state = _read_shop_state_retry(controller, recognizer)
    if state.next_box is None:
        raise RuntimeError("商店界面未找到「下一回合」按钮")
    print(
        f"[gambit] shop: 购买结束，剩余线索={state.clues}，点击下一回合",
        flush=True,
    )
    _click(controller, *box_center(state.next_box))
    if not _wait_for_shop_exit(controller, recognizer):
        raise RuntimeError("点击下一回合后仍未离开商店界面")


class GambitHandStepAction(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            run_hand_step(context)
            return True
        except Exception as exc:  # noqa: BLE001 - report any automation failure
            print(f"[gambit] action failed: {exc!r}", flush=True)
            return False


class GambitContinueToShopAction(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            run_continue_to_shop(context)
            return True
        except Exception as exc:  # noqa: BLE001 - report any automation failure
            print(f"[gambit] action failed: {exc!r}", flush=True)
            return False


class GambitShopStepAction(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            run_shop_step(context)
            return True
        except Exception as exc:  # noqa: BLE001 - report any automation failure
            print(f"[gambit] action failed: {exc!r}", flush=True)
            return False


class GambitAfterRunAction(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            run_after_run(context)
            return True
        except Exception as exc:  # noqa: BLE001 - report any automation failure
            print(f"[gambit] action failed: {exc!r}", flush=True)
            return False


class GambitRewardResumeAction(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            run_reward_resume(context)
            return True
        except Exception as exc:  # noqa: BLE001 - report any automation failure
            print(f"[gambit] action failed: {exc!r}", flush=True)
            return False


class GambitOvertimeChoiceAction(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            run_overtime_choice(context, _param_bool(argv, "play", False))
            return True
        except Exception as exc:  # noqa: BLE001 - report any automation failure
            print(f"[gambit] action failed: {exc!r}", flush=True)
            return False


class GambitNoopAction(CustomAction):
    """Config-only pipeline nodes use this action and are not executed."""

    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        return True


def register_agent_actions() -> None:
    """Register Gambit actions on the agent server.

    Kept as an explicit call so the core action logic can be imported and
    tested without loading MaaAgentServer.dll.
    """
    from maa.agent.agent_server import AgentServer

    AgentServer.custom_action("gambit_hand_step")(GambitHandStepAction)
    AgentServer.custom_action("gambit_continue_to_shop")(GambitContinueToShopAction)
    AgentServer.custom_action("gambit_shop_step")(GambitShopStepAction)
    AgentServer.custom_action("gambit_after_run")(GambitAfterRunAction)
    AgentServer.custom_action("gambit_reward_resume")(GambitRewardResumeAction)
    AgentServer.custom_action("gambit_overtime_choice")(GambitOvertimeChoiceAction)
    AgentServer.custom_action("gambit_noop")(GambitNoopAction)
