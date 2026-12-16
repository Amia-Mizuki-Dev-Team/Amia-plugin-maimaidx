"""computeRa AP/AP+ 加成单测（Gen 3.5 / 1.60）。

从生产源码 ``libraries/maimaidx_best_50.py`` AST 取出 ``is_ap_fc`` / ``computeRa``
本体执行（该模块顶层 ``from ..config import *`` 在无 nonebot 环境 import 不动）。
钉住：
1. 默认 ``ap=False`` 与旧公式逐档一致；
2. ``ap=True`` 在 floor 之后 +1（不是先加再 floor），``israte`` 元组同步；
3. ``onlyrate`` 只返回评级串，不受 ``ap`` 影响。
"""

from __future__ import annotations

import ast
import math
import unittest
from pathlib import Path
from typing import Tuple, Union

BEST50_FILE = Path(__file__).resolve().parents[1] / "libraries" / "maimaidx_best_50.py"


def _load_compute_ra():
    tree = ast.parse(BEST50_FILE.read_text(encoding="utf-8"))
    picked = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in ("is_ap_fc", "computeRa")
    ]
    namespace = {
        "math": math,
        "Tuple": Tuple,
        "Union": Union,
        "overload": lambda func: func,
    }
    exec(compile(ast.Module(body=picked, type_ignores=[]), str(BEST50_FILE), "exec"), namespace)
    return namespace["computeRa"], namespace["is_ap_fc"]


computeRa, is_ap_fc = _load_compute_ra()


class ComputeRaApBonusTest(unittest.TestCase):
    def test_default_behavior_unchanged(self):
        self.assertEqual(computeRa(13.0, 100.5), math.floor(13.0 * 1.005 * 22.4))
        self.assertEqual(computeRa(13.0, 100.5), 292)
        self.assertEqual(computeRa(13.0, 99.5), math.floor(13.0 * 0.995 * 21.1))
        self.assertEqual(computeRa(13.0, 100.0, israte=True), (280, 'SSS'))
        self.assertEqual(computeRa(13.0, 100.5, onlyrate=True), 'SSSp')

    def test_ap_adds_one_after_floor(self):
        base = computeRa(13.0, 100.5)
        self.assertEqual(computeRa(13.0, 100.5, ap=True), base + 1)
        self.assertEqual(computeRa(13.0, 100.5, ap=True), 293)
        # floor 之后再 +1：99.5% 的 13.0 为 floor(13.0*0.995*21.1)=272
        self.assertEqual(computeRa(13.0, 99.5), 272)
        self.assertEqual(computeRa(13.0, 99.5, ap=True), 273)
        # 达成率超过 100.5 仍封顶，AP +1 照加
        self.assertEqual(computeRa(13.0, 120.0, ap=True), base + 1)

    def test_israte_returns_rating_with_ap_and_rate_string(self):
        self.assertEqual(computeRa(13.0, 100.0, israte=True, ap=True), (281, 'SSS'))
        self.assertEqual(computeRa(13.0, 100.5, israte=True, ap=True), (293, 'SSSp'))

    def test_onlyrate_ignores_ap(self):
        self.assertEqual(computeRa(13.0, 100.5, onlyrate=True, ap=True), 'SSSp')
        self.assertEqual(computeRa(13.0, 98.5, onlyrate=True, ap=True), 'Sp')


class IsApFcTest(unittest.TestCase):
    def test_ap_and_app_only(self):
        for raw in ('ap', 'app', 'AP', ' App '):
            with self.subTest(fc=raw):
                self.assertTrue(is_ap_fc(raw))
        for raw in ('', None, 'fc', 'fcp', 'fc+', 'ap+'):
            with self.subTest(fc=raw):
                self.assertFalse(is_ap_fc(raw))


if __name__ == "__main__":
    unittest.main()
