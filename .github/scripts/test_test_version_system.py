#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试版体系（build_test_version.py / test_guard.py / make_release_notes.py）的单测。

这套体系有两条容易悄悄坏掉的不变量：

  · 生成清单 ↔ 磁盘目录双向对齐。只校验清单内文件的话，手放一个
    测试版目录会绕过 --check 的漂移检测。
  · 各项目「文件该叫什么」的规则不同（dircleaner 没有 _CN 后缀、
    没有 CURRENT_VERSION；submerge-pro 没有 CURRENT_VERSION）。规则
    写错时 test_guard 会对全部测试版误报，或反过来全都放行。

用法：
    python3 .github/scripts/test_test_version_system.py
    python3 -m unittest discover -s .github/scripts -p 'test_*.py'

退出码：0 = 全部通过；1 = 有用例失败。
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
import pathlib
import re
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]

sys.path.insert(0, str(SCRIPTS))

import make_release_notes as notes  # noqa: E402
import test_guard as guard  # noqa: E402


def _load_module(name: str, filename: str):
    """文件名以 test_ 开头，unittest discover 会把它当测试模块导入；
    生成器与 runner 同理需要按路径加载，不能直接 import。"""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


builder = _load_module("build_test_version", "build_test_version.py")
runner = _load_module("test_selftest_runner", "test_selftest_runner.py")


class TestTargetsManifest(unittest.TestCase):
    """生成清单本身必须自洽，否则 --check 会漏检或错检。"""

    def test_covers_all_five_projects(self):
        projects = {t["project"] for t in builder.TARGETS}
        self.assertEqual(
            projects,
            {"devkit", "writer", "persona", "dircleaner", "submerge-pro"},
        )

    def test_each_target_has_selftest_file(self):
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                self.assertTrue(
                    (SCRIPTS / t["selftest"]).exists(),
                    f"{t['selftest']} 不存在",
                )

    def test_base_paths_exist(self):
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                self.assertTrue(t["base_path"].exists(), t["base_path"])

    def test_out_dir_name_matches_test_name(self):
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                self.assertEqual(t["out_dir"].name, t["test_name"])

    def test_test_version_matches_language_suffix_rule(self):
        """dircleaner 不带 _CN，其余项目必须带。文件名与版本代号都由
        这一条规则推出，写错会让 test_guard 对整批测试版误报。"""
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                want_cn = t["project"] not in guard.NO_LANG_SUFFIX
                self.assertEqual(t["test_version"].endswith("_CN"), want_cn)

    def test_version_regex_accepts_all_test_names(self):
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                self.assertRegex(t["test_name"], guard.VERSION_RE)

    def test_baseline_dir_exists_in_code(self):
        """每个测试版的基线主干必须真实存在于 code/ 下。"""
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                base = guard.baseline_of(t["test_name"])
                self.assertTrue(
                    (ROOT / "projects" / t["project"] / "code" / base).is_dir(),
                    base,
                )

    def test_runner_covers_every_target(self):
        """runner 的 FILES 必须与生成器 TARGETS 一一对应。

        两份清单是分开维护的：新增项目时只改一处，自检实测会静默跳过
        那个项目，CI 仍然全绿——这是最危险的一类漏检。
        """
        targets = {(t["project"], t["out_dir"].name) for t in builder.TARGETS}
        files = {(p, v) for p, v, _ in runner.FILES}
        self.assertEqual(targets - files, set(), "TARGETS 里有、FILES 里没有")
        self.assertEqual(files - targets, set(), "FILES 里有、TARGETS 里没有")

    def test_runner_filenames_match_targets(self):
        """runner 里写的文件名必须等于生成器实际产出的文件名。"""
        by_project = {p: (v, f) for p, v, f in runner.FILES}
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                ver, fname = by_project[t["project"]]
                self.assertEqual(ver, t["test_name"])
                self.assertEqual(fname, f"deepseek_{t['test_version']}.html")


class TestGuardRules(unittest.TestCase):
    """test_guard 的项目级豁免，与 version_guard 的口径保持一致。"""

    def test_baseline_of_strips_only_test_suffix(self):
        self.assertEqual(guard.baseline_of("A1_VI_Φ1_Test1"), "A1_VI_Φ1")
        self.assertEqual(
            guard.baseline_of("A1_V_Φ9_Fix_Fix_Test2"), "A1_V_Φ9_Fix_Fix"
        )

    def test_baseline_of_keeps_skin_like_segments(self):
        """`_Fix` / `_Clean` 这类英文标识不是测试标记，不能被剥掉。"""
        self.assertEqual(guard.baseline_of("A1_I_Φ6_Test1"), "A1_I_Φ6")

    def test_cn_not_allowed_anywhere_in_middle(self):
        """目录名一律不带语言后缀：`_CN` 出现在任何位置都必须拒绝。

        回归点：原负向前查只挡「以 CN_TestN 结尾」，
        `A1_VI_Φ1_CN_Fix_Test1` 会被放行，与 version_guard 解析冲突。
        """
        for bad in ("A1_VI_Φ1_CN_Fix_Test1", "A1_VI_Φ1_CN_Test1",
                    "A1_VI_Φ1_Test1_CN"):
            with self.subTest(v=bad):
                self.assertIsNone(guard.VERSION_RE.match(bad))
        self.assertIsNotNone(guard.VERSION_RE.match("A1_VI_Φ1_Fix_Test1"))

    def test_version_regex(self):
        ok = ["A1_VI_Φ1_Test1", "A1_II_Φ15_Test1", "A1_V_Φ9_Fix_Fix_Test12"]
        bad = ["A1_VI_Φ1", "A1_VI_Φ1_Test", "T1", "A1_VI_Φ1_CN_Test1"]
        for v in ok:
            with self.subTest(v=v):
                self.assertRegex(v, guard.VERSION_RE)
        for v in bad:
            with self.subTest(v=v):
                self.assertIsNone(guard.VERSION_RE.match(v))

    def test_no_lang_suffix_matches_dircleaner_only(self):
        self.assertEqual(guard.NO_LANG_SUFFIX, {"dircleaner"})

    def test_no_current_version_covers_dircleaner_and_submerge(self):
        self.assertEqual(
            guard.NO_CURRENT_VERSION, {"dircleaner", "submerge-pro"}
        )


class TestHtmlSkeletonCheck(unittest.TestCase):
    """导航页骨架检查：浏览器会容错，守卫必须自己抓。

    回归点：writer / persona / dircleaner / submerge-pro 的测试版导航页
    曾因生成脚本只切到 `</style>` 而漏掉 `</head>`，八个页面全部静默通过
    了 link_check、smoke 与 test_guard，直到人工审查才发现。
    """

    def _check(self, body: str):
        """直接断言返回值，不读模块级 problems——避免测试间互相污染。"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.html"
            path.write_text(body, encoding="utf-8")
            return guard.check_html_skeleton(path)

    def test_complete_page_passes(self):
        page = (
            "<!DOCTYPE html><html lang='zh-CN'><head><title>t</title></head>"
            "<body><p>x</p></body></html>"
        )
        self.assertEqual(self._check(page), [])

    def test_missing_head_close_is_reported(self):
        page = "<!DOCTYPE html><html><head><title>t</title><body>x</body></html>"
        problems = self._check(page)
        self.assertTrue(any("</head>" in p for p in problems), problems)

    def test_missing_doctype_is_reported(self):
        page = "<html><head></head><body>x</body></html>"
        problems = self._check(page)
        self.assertTrue(any("DOCTYPE" in p for p in problems), problems)

    def test_header_tag_does_not_satisfy_head(self):
        """`<header>` 与 `<head>` 前缀相同，必须按词边界识别，不能误判通过。"""
        page = (
            "<!DOCTYPE html><html><header></header><body>x</body></html>"
        )
        problems = self._check(page)
        self.assertTrue(any("<head> 起始标签" in p for p in problems), problems)


class TestGeneratorNewlineTolerance(unittest.TestCase):
    """生成器必须容忍正式版是 CRLF 的（Windows 编辑器常见）。

    回归点：锚点写的是「版本代号：…LF」，正式版若被存成 CRLF，
    生成器会报「锚点未唯一命中 0 次」——错误信息完全误导真因。
    """

    def test_crlf_base_produces_same_output_as_lf(self):
        import tempfile
        spec = dict(builder.TARGETS[1])   # writer
        base = spec["base_path"]
        lf = base.read_bytes()
        crlf = (
            lf.replace(bytes([13, 10]), bytes([10]))
            .replace(bytes([10]), bytes([13, 10]))
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_base = pathlib.Path(tmp) / base.name
            tmp_base.write_bytes(crlf)
            spec_crlf = dict(spec, base_path=tmp_base)
            try:
                _, data_crlf = builder.build_one(spec_crlf)
            except builder.BuildError as e:
                self.fail(f"CRLF 正式版导致生成失败：{e}")
        # LF 基线正常生成
        _, data_lf = builder.build_one(spec)
        # baseSha 注释会因源文件字节不同而不同，比对时剔除那一行
        def strip_sha(b):
            nl = bytes([10])
            return nl.join(
                ln for ln in b.split(nl) if b"baseSha=" not in ln
            )
        self.assertEqual(strip_sha(data_crlf), strip_sha(data_lf),
                         "CRLF 与 LF 的正式版应产出一致（除 baseSha）的测试版")


class TestNavPagesSkeleton(unittest.TestCase):
    """全部导航页的 HTML 骨架必须闭合。

    回归点：骨架检查原先只覆盖 projects/*/test/ 下的页面，
    submerge-pro 落地页与 Φ10 目录页以 </body> 结尾、漏了 </html> 却长期
    无人发现（浏览器容错掩盖了问题）。
    """

    def test_all_nav_pages_have_closing_html(self):
        broken = []
        for p in pathlib.Path(ROOT).rglob("index.html"):
            rel = p.relative_to(ROOT)
            if ".git" in rel.parts:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            if "</html>" not in text:
                broken.append(rel.as_posix())
        self.assertEqual(broken, [], f"缺 </html> 的页面：{broken}")


class TestSelftestCountsMatchScripts(unittest.TestCase):
    """发布说明里的自检项数必须与自检脚本里实际的 check(...) 数量一致。

    回归点：`SELFTEST_COUNTS` 是手写常量，与脚本各改各的；项数写错时
    用户看到「内置 17 项自检」而实际只有 15 项，无从发现。
    """

    def _count_checks(self, path: pathlib.Path) -> int:
        return len(re.findall(r"check\('", path.read_text(encoding="utf-8")))

    def test_each_project_count_matches_its_script(self):
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                script = SCRIPTS / t["selftest"]
                actual = self._count_checks(script)
                declared = notes.SELFTEST_COUNTS[t["project"]]
                self.assertEqual(
                    actual, declared,
                    f"{t['selftest']} 实际 {actual} 项，SELFTEST_COUNTS 写的是 {declared}",
                )


class TestSelftestCounts(unittest.TestCase):
    """发布说明里的自检项数按项目取值，不再是写死的 17。"""

    def test_each_project_has_an_entry(self):
        for t in builder.TARGETS:
            with self.subTest(project=t["project"]):
                self.assertIn(t["project"], notes.SELFTEST_COUNTS)

    def test_unknown_project_falls_back(self):
        self.assertEqual(
            notes.selftest_count("no-such-project"), notes.SELFTEST_COUNT
        )

    def test_known_project_returns_its_own_count(self):
        self.assertEqual(notes.selftest_count("submerge-pro"), 14)
        self.assertEqual(notes.selftest_count("devkit"), 17)



class TestLatestTarget(unittest.TestCase):
    """行为测试的默认目标必须自动跟随最新主线，不能写死版本号。

    回归点：此前四个脚本都写死具体版本文件。主线一升级，devkit 会直接
    报「找不到目标文件」，persona 的三套测试则继续测旧版本而仍然全绿
    ——后者更危险，它绿的已经不是线上那份代码。
    """

    def setUp(self):
        import latest_target as m
        self.m = m

    def test_roman_ordering_not_lexicographic(self):
        """A1_VI_Φ1 必须排在 A1_V_Φ11 之后（VI > V，而不是字典序）。"""
        self.assertGreater(
            self.m._trunk_sort_key("A1_VI_Φ1"),
            self.m._trunk_sort_key("A1_V_Φ11"),
        )

    def test_phi_numbering_within_same_roman(self):
        self.assertGreater(
            self.m._trunk_sort_key("A1_II_Φ15"),
            self.m._trunk_sort_key("A1_II_Φ9"),
        )

    def test_archive_excluded_from_trunks(self):
        trunks = self.m.list_trunks("devkit")
        self.assertTrue(trunks, "devkit 应有正式主干")
        self.assertFalse(
            [t for t in trunks if t.endswith("_fix-archive")],
            "归档目录不得出现在主干列表里",
        )

    def test_current_projects_resolve_to_existing_files(self):
        """五个项目都必须能定位到一个真实存在的默认款文件。"""
        for project in ("devkit", "writer", "persona", "dircleaner", "submerge-pro"):
            with self.subTest(project=project):
                path = self.m.default_product(project)
                self.assertIsNotNone(path, f"{project} 未定位到目标文件")
                self.assertTrue(path.exists(), path)

    def test_prefers_default_skin_over_variants(self):
        """有多个皮肤变体时，必须选不带后缀的默认款。"""
        for project in ("writer", "persona", "submerge-pro"):
            with self.subTest(project=project):
                path = self.m.default_product(project)
                trunk = self.m.latest_trunk(project)
                stem = path.stem.removeprefix("deepseek_")
                self.assertIn(stem, (trunk, f"{trunk}_CN"))

    def test_resolve_prefers_env_override(self):
        got = self.m.resolve("devkit", "some/override.html")
        # Windows 上 Path 会把 / 规范成 \，按路径语义比较而不是按字符串
        self.assertEqual(pathlib.PurePath(got), pathlib.PurePath("some/override.html"))

    def test_missing_project_returns_none(self):
        self.assertIsNone(self.m.latest_trunk("no-such-project"))
        self.assertIsNone(self.m.default_product("no-such-project"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
