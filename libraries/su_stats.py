"""Phase B 显式遥测上报 helper（Amia-plugin-Summary 设计 B6 统一代码段）。

消费方只 require 人人都依赖的 amia_core，不新增对 Summary 的 require 边；
Provider 缺失 / 调用异常一律静默降级——遥测绝不影响业务。
三档加载与 libraries/maimaidx_best_50.py:32-43 同构：离线单测里三档全失败
时 core 为 None，上报自然 no-op。
"""

try:
    from nonebot import require

    core = require("amia_core")
except Exception:  # noqa: BLE001 - 任何加载失败都只是「没有遥测」
    try:
        from src.plugins import amia_core as core  # type: ignore[no-redef]
    except Exception:  # noqa: BLE001
        try:
            import amia_core as core  # type: ignore[no-redef]
        except Exception:  # noqa: BLE001
            core = None  # type: ignore[assignment]

from loguru import logger as log

SU_PLUGIN_ID = "Amia-plugin-maimaidx"
"""上报归属插件 id = nonebot 目录插件名（与 hook 路线口径同键，su 总览可对齐）。"""


async def _su_record(
    feature: str,
    *,
    delta: int = 1,
    trigger_user: object = None,
    trigger_group: object = None,
) -> None:
    """登记一次本仓功能的显式使用计数；任何失败静默吞掉，只留 debug 日志。"""
    try:
        if core is None:
            return
        provider = core.registry.get_stats_provider("summary")
        if provider is None:
            return
        await core.call_provider_safe(
            provider.record,
            feature=feature,
            plugin=SU_PLUGIN_ID,
            delta=delta,
            source="explicit",
            trigger_user=None if trigger_user is None else str(trigger_user),
            trigger_group=None if trigger_group is None else str(trigger_group),
        )
    except Exception as exc:  # noqa: BLE001 - 遥测失败绝不冒泡进业务
        log.debug(f"[su] 遥测上报失败（忽略）: feature={feature!r} err={exc!r}")
