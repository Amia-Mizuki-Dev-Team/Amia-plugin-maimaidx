"""config.version_names 版本表纯配置断言（CiRCLE 1.60 收录 + 去重）。"""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
_PKG = "_maidx_config_under_test"


def _load_config():
    """按合成包加载真实 config.py：stub 掉 nonebot 与 .dependencies 的副作用。"""
    package = types.ModuleType(_PKG)
    package.__path__ = [str(PLUGIN_ROOT)]
    dependencies = types.ModuleType(f"{_PKG}.dependencies")
    dependencies.load_env_layers = lambda *args, **kwargs: None

    nonebot_stub = types.ModuleType("nonebot")

    class _Driver:
        config = types.SimpleNamespace(nickname=["maimaidx-test"])

    nonebot_stub.get_driver = lambda: _Driver()
    nonebot_stub.get_plugin_config = lambda cls: cls()

    spec = importlib.util.spec_from_file_location(
        f"{_PKG}.config", PLUGIN_ROOT / "config.py",
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {
        "nonebot": nonebot_stub,
        _PKG: package,
        f"{_PKG}.dependencies": dependencies,
        f"{_PKG}.config": module,
    }):
        spec.loader.exec_module(module)
    return module


config = _load_config()


class VersionNamesTest(unittest.TestCase):
    def test_latest_is_circle(self):
        self.assertEqual(config.version_names[-1], "maimai でらっくす CiRCLE")

    def test_tail_contains_prism_plus_and_circle(self):
        self.assertEqual(
            config.version_names[-2:],
            ["maimai でらっくす PRiSM PLUS", "maimai でらっくす CiRCLE"],
        )

    def test_no_duplicates(self):
        self.assertEqual(len(config.version_names), len(set(config.version_names)))


if __name__ == "__main__":
    unittest.main()
