"""maimaidx_music_info 曲目版本名取值测试（basic_info 实测只有 ``from`` 键）。

music_data.json 每首曲的 basic_info 只有 ``from`` 没有 ``version``，
``Music.__getattr__`` 对缺失键返回 None，旧实现 ``music.basic_info.version`` 恒为 None：
「最新版本曲进 B15」判定永不命中、版本图片文件名拼成 "None.png"。

验证：
- 真实 Music.basic_info.version 确实为 None（复现旧实现前提）；
- _music_version_name 从 from 取版本名（兼容旧数据里的 version 键）；
- _is_latest_version_music 对 ``from='maimai でらっくす CiRCLE'`` 命中最新版本，
  旧版本曲不命中；
- 源码里不再有 ``basic_info.version`` 直取。
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
INFO_FILE = PLUGIN_ROOT / "libraries" / "maimaidx_music_info.py"
MUSIC_FILE = PLUGIN_ROOT / "libraries" / "maimaidx_music.py"
LATEST = "maimai でらっくす CiRCLE"


def _exec_defs():
    """按 AST 从生产源码取出真实 Music 类与两个版本名 helper 原样执行。"""
    ns = {}
    for path, node_type, names in (
        (MUSIC_FILE, ast.ClassDef, ("Music",)),
        (INFO_FILE, ast.FunctionDef,
         ("_music_version_name", "_is_latest_version_music")),
    ):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, node_type) and n.name in names]
        missing = set(names) - {n.name for n in nodes}
        if missing:
            raise AssertionError(f"{path.name} 缺少定义: {sorted(missing)}")
        mod = ast.Module(body=nodes, type_ignores=[])
        ast.fix_missing_locations(mod)
        exec(compile(mod, str(path), "exec"), ns)
    return ns


class MusicInfoVersionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = _exec_defs()
        cls.Music = cls.ns["Music"]
        cls.version_name = staticmethod(cls.ns["_music_version_name"])
        cls.is_latest = staticmethod(cls.ns["_is_latest_version_music"])

    def test_real_basic_info_has_from_and_no_version(self):
        music = self.Music({"basic_info": {"from": LATEST}})
        self.assertIsNone(music.basic_info.version)
        self.assertEqual(self.version_name(music), LATEST)

    def test_latest_version_music_hits_b15_branch(self):
        for ver in (LATEST, "CiRCLE"):
            with self.subTest(version=ver):
                music = self.Music({"basic_info": {"from": ver}})
                self.assertTrue(self.is_latest(music, LATEST))

    def test_old_version_music_does_not_hit_b15_branch(self):
        music = self.Music({"basic_info": {"from": "maimai でらっくす PRiSM PLUS"}})
        self.assertFalse(self.is_latest(music, LATEST))

    def test_legacy_version_key_is_still_supported(self):
        music = self.Music({"basic_info": {"version": "maimai"}})
        self.assertEqual(self.version_name(music), "maimai")

    def test_source_no_longer_reads_basic_info_version_directly(self):
        source = INFO_FILE.read_text(encoding="utf-8")
        self.assertNotIn("basic_info.version", source)


if __name__ == "__main__":
    unittest.main()
