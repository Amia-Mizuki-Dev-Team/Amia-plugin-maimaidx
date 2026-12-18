"""渲染命令防刷屏冷却守卫（libraries/render_cooldown.py）与 matcher 注册口径。

两段结构：
1. 直接 exec 冷却模块源码（纯标准库、不 import nonebot/.env），被测的是
   生产源码本体（手法同 tests/test_b50_critique_guard.py）；
2. AST 核对 command/*.py 的注册：重渲染 handler 头部必须接冷却守卫，
   matcher 的 block 取值与 reviewer 审计表一致（非锚定 pattern 显式
   block=False，锚定的显式 block=True）。

背景：``block=True`` 的语义是「阻断同事件内更低 priority 的 matcher 链」，
**不防连发、不排队**；防刷屏靠冷却窗口（8dc9ce8 的口径误读已在 2026-12-19 修正）。
"""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MODULE_FILE = REPO / "libraries" / "render_cooldown.py"
COMMAND_DIR = REPO / "command"


class _FakeTime:
    """替换 exec 命名空间里的 time，提供可控虚拟时钟（不真等待）。"""

    def __init__(self, start: float = 1000.0):
        self.now = start

    def monotonic(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _Event:
    def __init__(self, user_id=10001, group_id=20002, self_id=30003):
        self.user_id = user_id
        self.group_id = group_id
        self.self_id = self_id


def _load_module():
    ns: dict = {}
    exec(compile(MODULE_FILE.read_text(encoding="utf-8"), str(MODULE_FILE), "exec"), ns)
    fake = _FakeTime()
    ns["time"] = fake
    return ns, fake


class CooldownBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.ns, self.clock = _load_module()
        self.check = self.ns["check_message_cooldown"]
        self.notice = self.ns["cooldown_notice"]

    def test_second_shot_within_window_rejected(self):
        event = _Event()
        self.assertIsNone(self.check(event, "best50", 5.0))
        left = self.check(event, "best50", 5.0)
        self.assertIsNotNone(left, "窗口内连发的第二次必须被拒绝")
        self.assertGreater(left, 0.0)
        self.assertLessEqual(left, 5.0)

    def test_rejected_shot_does_not_extend_window(self):
        event = _Event()
        self.assertIsNone(self.check(event, "best50", 5.0))
        self.assertIsNotNone(self.check(event, "best50", 5.0))
        self.clock.advance(4.9)
        self.assertIsNotNone(self.check(event, "best50", 5.0))
        self.clock.advance(0.2)
        self.assertIsNone(self.check(event, "best50", 5.0), "窗口从首次放行起算，被拒不刷新")

    def test_window_expiry_allows_again(self):
        event = _Event()
        self.assertIsNone(self.check(event, "b50", 5.0))
        self.clock.advance(5.0)
        self.assertIsNone(self.check(event, "b50", 5.0))

    def test_default_window_used_when_unspecified(self):
        self.assertEqual(self.ns["DEFAULT_COOLDOWN_SECONDS"], 5.0)
        event = _Event()
        self.assertIsNone(self.check(event, "minfo"))
        self.assertIsNotNone(self.check(event, "minfo"))

    def test_window_zero_disables_guard(self):
        event = _Event()
        for _ in range(3):
            self.assertIsNone(self.check(event, "best50", 0))

    def test_dimensions_independent(self):
        base = _Event()
        self.assertIsNone(self.check(base, "best50", 5.0))
        self.assertIsNone(self.check(base, "ap50", 5.0), "不同命令互不影响")
        self.assertIsNone(self.check(_Event(user_id=99999), "best50", 5.0), "不同用户互不影响")
        self.assertIsNone(self.check(_Event(group_id=88888), "best50", 5.0), "不同群互不影响")
        self.assertIsNone(self.check(_Event(group_id=None), "best50", 5.0), "私聊与群聊互不影响")

    def test_private_scope_isolated_by_self_id(self):
        self.assertIsNone(self.check(_Event(group_id=None, self_id=1), "best50", 5.0))
        self.assertIsNone(self.check(_Event(group_id=None, self_id=2), "best50", 5.0))
        self.assertIsNotNone(self.check(_Event(group_id=None, self_id=1), "best50", 5.0))

    def test_notice_text_explains_reason_and_next_step(self):
        text = self.notice(2.1)
        self.assertIn("冷却", text, "提示需说明原因")
        self.assertIn("3 秒", text, "剩余秒数向上取整，给出下一步")
        self.assertIn("刚刚", text)

    def test_reset_clears_state(self):
        event = _Event()
        self.assertIsNone(self.check(event, "best50", 5.0))
        self.ns["reset"]()
        self.assertIsNone(self.check(event, "best50", 5.0))


# —— 以下按 reviewer 审计表（20-reviewer-ux4-review F1/F2）钉死注册口径 ——

# 重渲染命令：各自 handler 的第一条语句必须调用冷却守卫
GUARDED_HANDLERS: dict[str, list[str]] = {
    "mai_base.py": ["user_profile", "render_curve", "render_recent", "render_heatmap"],
    "mai_score.py": ["best50", "ap50", "minfo", "ginfo"],
    "mai_search.py": [
        "search_music", "search_base", "search_bpm", "search_artist",
        "search_charter", "search_alias_song", "query_chart",
    ],
    "mai_table.py": [
        "rating_table", "rating_table_pfm", "plate_table_pfm", "rise_score",
        "plate_process", "level_process", "level_achievement_list",
    ],
    "mai_filter.py": ["waterfish_filter"],
    "mai_pass.py": ["dxpass"],
}

# 12 个非 on_command matcher 的期望 block 值：
# False = 非锚定/仅尾锚定（普通聊天句尾或子串命中，block=True 会静默吞掉 p>1 链）
BLOCK_EXPECT: dict[str, bool] = {
    "alias_song": True,            # ^…$ 双端锚定
    "query_chart": False,          # 仅尾锚定 \bid\d$
    "search_alias_song": False,    # on_endswith 尾命中
    "update_table": True,          # on_fullmatch
    "update_plate": True,          # on_fullmatch
    "rating_table": False,         # 两端不锚定（子串命中）
    "rating_table_pfm": True,      # ^…$ 双端锚定
    "plate_table_pfm": True,       # ^…$ 双端锚定
    "rise_score": True,            # ^ 锚定句首命令形
    "plate_process": True,         # ^ 锚定
    "level_process": True,         # ^ 锚定
    "level_achievement_list": True,  # ^ 锚定
}

_FACTORY_NAMES = frozenset({"on_command", "on_regex", "on_fullmatch", "on_endswith", "on_message"})


def _parse_registrations(filename: str) -> dict[str, tuple[str, dict[str, ast.expr]]]:
    tree = ast.parse((COMMAND_DIR / filename).read_text(encoding="utf-8"))
    found: dict[str, tuple[str, dict[str, ast.expr]]] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target, call = node.targets[0], node.value
        if (
            isinstance(target, ast.Name)
            and isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id in _FACTORY_NAMES
        ):
            found[target.id] = (call.func.id, {kw.arg: kw.value for kw in call.keywords})
    return found


def _handle_decorator(dec: ast.expr) -> str | None:
    """``@name.handle()``` 装饰器取回 name；其他形态返回 None。"""
    call = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(call, ast.Attribute) and call.attr == "handle" and isinstance(call.value, ast.Name):
        return call.value.id
    return None


def _first_statement_calls_guard(tree: ast.AST, matcher: str) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        hit = any(
            _handle_decorator(dec) == matcher for dec in node.decorator_list
        )
        if not hit:
            continue
        first = node.body[0]
        value = first.value if isinstance(first, ast.Assign) else first
        return (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id == "check_message_cooldown"
        )
    return False


class MatcherRegistrationTests(unittest.TestCase):
    def test_on_command_matchers_all_block_true(self) -> None:
        for py in sorted(COMMAND_DIR.glob("*.py")):
            for name, (factory, kwargs) in _parse_registrations(py.name).items():
                if factory != "on_command":
                    continue
                with self.subTest(file=py.name, matcher=name):
                    self.assertIn("block", kwargs, "SPEC-9.5：on_command 必须显式写 block=")
                    self.assertTrue(
                        ast.literal_eval(kwargs["block"]),
                        "on_command 是明确命令触发，吞链即命令意图，保持 block=True",
                    )

    def test_non_command_block_values_match_audit(self) -> None:
        seen: set[str] = set()
        for py in sorted(COMMAND_DIR.glob("*.py")):
            for name, (factory, kwargs) in _parse_registrations(py.name).items():
                if name not in BLOCK_EXPECT:
                    continue
                seen.add(name)
                with self.subTest(file=py.name, matcher=name, factory=factory):
                    self.assertIn("block", kwargs)
                    self.assertEqual(bool(ast.literal_eval(kwargs["block"])), BLOCK_EXPECT[name])

    def test_guess_solve_listener_keeps_default_block(self) -> None:
        registrations = _parse_registrations("mai_guess.py")
        self.assertEqual(registrations["guess_music_solve"][0], "on_message")
        self.assertNotIn(
            "block",
            registrations["guess_music_solve"][1],
            "被动监听器命中猜歌群全部消息，刻意保持默认 block=False（见 mai_guess.py 注释）",
        )

    def test_heavy_render_handlers_wired_to_cooldown(self) -> None:
        for filename, matchers in GUARDED_HANDLERS.items():
            tree = ast.parse((COMMAND_DIR / filename).read_text(encoding="utf-8"))
            for matcher in matchers:
                with self.subTest(file=filename, matcher=matcher):
                    self.assertTrue(
                        _first_statement_calls_guard(tree, matcher),
                        "重渲染命令的 handler 第一条语句必须调用 check_message_cooldown",
                    )


if __name__ == "__main__":
    unittest.main()
