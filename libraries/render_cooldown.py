"""重渲染命令的冷却去重守卫（防刷屏的正主）。

NoneBot 的 ``block=True`` 只在**同一条事件**内阻断更低 priority 的 matcher 链，
对连发的不同消息既不排队也不拦截（nonebot 2.5.0 ``message.py`` 的
``block`` 语义，见 reviewer 审计 20-reviewer-ux4-review F1）；刷屏防护因此
由本模块承担：按（会话/用户/命令）维度做滑动窗口，窗口内重复触发直接拒绝
并给出剩余秒数的人话提示。

纯标准库实现、不 import nonebot/config —— 与 ``tests/test_b50_critique_guard.py``
同路线，单测可直接 exec 本源码验证被测本体，不被 .env 依赖链拖累。
"""
from __future__ import annotations

import math
import time
from typing import Dict, Optional, Tuple

# 默认冷却窗口（秒）；命令处调用时传入 maiconfig.render_cooldown_seconds 覆盖
DEFAULT_COOLDOWN_SECONDS: float = 5.0

# key = (会话域, 用户, 命令) -> 冷却截止时间（time.monotonic 基准）
_hits: Dict[Tuple[str, str, str], float] = {}

# 容量兜底：表项超阈值时顺带清除已过期项，防止长期慢涨
_MAX_TRACKED = 4096


def reset() -> None:
    """清空冷却表（单测与热重载场景用）。"""
    _hits.clear()


def _event_scope(event: object) -> str:
    group_id = getattr(event, "group_id", None)
    if group_id:
        return f"g{group_id}"
    # 私聊没有 group_id：按 bot 身份隔离，避免多 bot 部署互相误伤
    return f"dm:{getattr(event, 'self_id', '')}"


def check_message_cooldown(
    event: object, command: str, window: Optional[float] = None
) -> Optional[float]:
    """放行则记录本次并返回 None；命中冷却则返回剩余秒数（不刷新窗口）。

    ``window`` <= 0 表示禁用守卫（配置项可关掉冷却，只保留链阻断行为）。
    被拒的请求不延长窗口，保证拒绝提示本身不会把后续正常请求再推远。
    """
    if window is None:
        window = DEFAULT_COOLDOWN_SECONDS
    if window <= 0:
        return None
    now = time.monotonic()
    key = (_event_scope(event), str(getattr(event, "user_id", "")), command)
    deadline = _hits.get(key)
    if deadline is not None and now < deadline:
        return deadline - now
    _hits[key] = now + window
    if len(_hits) > _MAX_TRACKED:
        for stale in [k for k, v in _hits.items() if v <= now]:
            _hits.pop(stale, None)
    return None


def cooldown_notice(left_seconds: float) -> str:
    """连发被拒时的人话提示：说明原因（刚触发过）+ 下一步（等 X 秒）。"""
    return f"刚刚已经发起过这个查询啦（防刷屏冷却），请 {math.ceil(left_seconds)} 秒后再来～"
