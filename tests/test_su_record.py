"""Phase B 显式上报接线回归：假 Provider 断言 record 参数 + 降级路径零抛。"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from libraries import su_stats  # noqa: E402


def _fake_core(provider) -> SimpleNamespace:
    async def call_provider_safe(func, *args, **kwargs):
        return await func(*args, **kwargs)

    return SimpleNamespace(
        registry=SimpleNamespace(get_stats_provider=lambda name: provider),
        call_provider_safe=call_provider_safe,
    )


class SuRecordTests(unittest.TestCase):
    def test_record_called_with_contract_kwargs(self):
        calls = []

        class FakeProvider:
            async def record(self, **kwargs):
                calls.append(kwargs)
                return {"queued": 1}

        su_stats.core = _fake_core(FakeProvider())
        try:
            asyncio.run(
                su_stats._su_record(
                    "B50 与 AP50 出图", trigger_user=123, trigger_group=456
                )
            )
        finally:
            su_stats.core = None
        self.assertEqual(
            calls,
            [
                {
                    "feature": "B50 与 AP50 出图",
                    "plugin": "Amia-plugin-maimaidx",
                    "delta": 1,
                    "source": "explicit",
                    "trigger_user": "123",
                    "trigger_group": "456",
                }
            ],
        )

    def test_missing_core_or_provider_degrades_silently(self):
        su_stats.core = None
        asyncio.run(su_stats._su_record("曲目检索"))  # 不得抛出
        su_stats.core = _fake_core(None)
        try:
            asyncio.run(su_stats._su_record("曲目检索"))  # Provider 缺失也不得抛出
        finally:
            su_stats.core = None

    def test_provider_explosion_degrades_silently(self):
        class BoomRegistry:
            def get_stats_provider(self, _name):
                raise RuntimeError("registry 损坏")

        su_stats.core = SimpleNamespace(
            registry=BoomRegistry(), call_provider_safe=None
        )
        try:
            asyncio.run(su_stats._su_record("谱面与分数线查询"))
        finally:
            su_stats.core = None


if __name__ == "__main__":
    unittest.main()
