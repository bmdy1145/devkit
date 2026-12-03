#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auto_release 发布决策的单元测试。

这些函数是纯逻辑（只读仓库目录结构、不碰网络），非常适合钉行为：
「改哪个项目发哪个项目的标签」这条规则出错时后果是发错 Release，
错误难以及时发现，值得用测试守住。

用法：
    python3 .github/scripts/test_release_planning.py
    python3 -m unittest discover -s .github/scripts -p 'test_*.py'

退出码：0 = 全部通过；1 = 有用例失败。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

# Windows 控制台默认不是 UTF-8，用例里的中文说明会打印成乱码
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent))

import auto_release as ar  # noqa: E402


def f(path: str, status: str = "modified") -> dict:
    return {"filename": path, "status": status}


class TestScanChanges(unittest.TestCase):
    def test_groups_by_project_and_trunk(self):
        files = [
            f("projects/devkit/code/A1_V_Φ9/deepseek_A1_V_Φ9_CN.html"),
            f("projects/writer/code/A1_I_Φ3/deepseek_A1_I_Φ3_CN.html"),
        ]
        out = ar.scan_changes(files)
        self.assertEqual(out["devkit"]["trunks"], ["A1_V_Φ9"])
        self.assertEqual(out["writer"]["trunks"], ["A1_I_Φ3"])

    def test_index_page_only_yields_no_project(self):
        """只改 code/index.html 时项目不出现在结果里——没有主干要发布。"""
        out = ar.scan_changes([f("projects/writer/code/index.html")])
        self.assertEqual(out, {})

    def test_skips_renamed(self):
        """整棵目录搬迁的那次提交都是 renamed，不能算成「所有主干都改了」。"""
        out = ar.scan_changes(
            [f("projects/devkit/code/A1_V_Φ9/deepseek_A1_V_Φ9_CN.html", "renamed")]
        )
        self.assertEqual(out, {})

    def test_ignores_non_project_paths(self):
        out = ar.scan_changes(
            [f("README.md"), f(".github/scripts/auto_release.py"), f("docs/branching.md")]
        )
        self.assertEqual(out, {})

    def test_dedupes_repeated_trunk(self):
        out = ar.scan_changes(
            [
                f("projects/writer/code/A1_I_Φ3/a.html"),
                f("projects/writer/code/A1_I_Φ3/b.html"),
            ]
        )
        self.assertEqual(out["writer"]["trunks"], ["A1_I_Φ3"])


class TestPlanAuto(unittest.TestCase):
    def test_writer_trunk_change_releases_writer_only(self):
        """这是原始缺陷的直接回归：改 Writer 不能给 DevKit 发 Release。"""
        targets, _ = ar.plan_auto([f("projects/writer/code/A1_I_Φ3/x.html")])
        projects = [p for p, _, _ in targets]
        self.assertNotIn("devkit", projects)
        self.assertIn("writer", projects)
        self.assertEqual(
            [m for p, _, m in targets if p == "writer"],
            ["changed"],
        )

    def test_docs_only_releases_nothing(self):
        targets, reason = ar.plan_auto([f("README.md")])
        self.assertEqual(targets, [])
        self.assertIn("不发布任何 Release", reason)

    def test_index_only_releases_nothing(self):
        """索引页不是交付物：只改 code/index.html 不应发任何 Release。

        2026-11-21 之前这里会给最新主干发一个 no_changes Release，
        一次纯文案改动因此烧掉了每个项目的一个标签名。
        """
        targets, reason = ar.plan_auto([f("projects/writer/code/index.html")])
        self.assertEqual(targets, [])
        self.assertIn("不发布任何 Release", reason)

    def test_trunk_index_page_releases_nothing(self):
        """主干目录内的 index.html 同样不是交付物，不该触发该主干的发布。"""
        targets, reason = ar.plan_auto(
            [f("projects/devkit/code/A1_V_Φ9/index.html")]
        )
        self.assertEqual(targets, [])
        self.assertIn("不发布任何 Release", reason)

    def test_nested_index_page_releases_nothing(self):
        """主干下更深层目录里的 index.html 也不算交付物。

        判断按文件名而非固定层级：若将来主干下出现子目录（如 assets/），
        该子目录的 index.html 改动同样不该触发发布，否则 2026-11-21 的
        连发问题会复发。
        """
        targets, reason = ar.plan_auto(
            [f("projects/devkit/code/A1_V_Φ9/sub/index.html")]
        )
        self.assertEqual(targets, [])
        self.assertIn("不发布任何 Release", reason)

    def test_nested_non_index_file_still_releases(self):
        """深层目录里的非 index.html 仍算交付物改动，不能一并跳过。"""
        targets, _ = ar.plan_auto(
            [f("projects/devkit/code/A1_V_Φ9/sub/notes.html")]
        )
        self.assertEqual(targets, [("devkit", "A1_V_Φ9", "changed")])

    def test_both_projects_changed(self):
        targets, _ = ar.plan_auto(
            [
                f("projects/devkit/code/A1_V_Φ9/x.html"),
                f("projects/writer/code/A1_I_Φ3/y.html"),
            ]
        )
        self.assertEqual(
            sorted((p, t) for p, t, _ in targets),
            sorted([("devkit", "A1_V_Φ9"), ("writer", "A1_I_Φ3")]),
        )

    def test_same_project_multiple_trunks(self):
        """同一项目下多个主干同时有交付物改动时，每个主干各发一个 Release。

        与 test_both_projects_changed 互补：那条测的是「多项目各一个主干」，
        这条测「一个项目内多主干」——扫描时不能只保留第一个主干。
        """
        targets, _ = ar.plan_auto(
            [
                f("projects/devkit/code/A1_VI_Φ1/a.html"),
                f("projects/devkit/code/A1_V_Φ9/b.html"),
            ]
        )
        self.assertEqual(
            sorted((p, t) for p, t, _ in targets),
            sorted([("devkit", "A1_VI_Φ1"), ("devkit", "A1_V_Φ9")]),
        )

    def test_same_project_multiple_trunks_scan(self):
        """scan_changes 层同样不能只留一个主干。"""
        out = ar.scan_changes(
            [
                f("projects/devkit/code/A1_VI_Φ1/a.html"),
                f("projects/devkit/code/A1_V_Φ9/b.html"),
            ]
        )
        self.assertEqual(sorted(out["devkit"]["trunks"]), sorted(["A1_VI_Φ1", "A1_V_Φ9"]))

    def test_unknown_comparison_releases_nothing(self):
        """compare 失败时不能退化为全量发版：一次异常会连发十几个 Release。

        改成「本次不自动发版 + 日志说明」，需要时手动 dispatch 补发。
        """
        targets, reason = ar.plan_auto(None)
        self.assertEqual(targets, [])
        self.assertIn("不自动发版", reason)

    def test_targets_are_triples_so_modes_cannot_desync(self):
        targets, _ = ar.plan_auto([f("projects/writer/code/A1_I_Φ3/x.html")])
        for item in targets:
            self.assertEqual(len(item), 3)


class TestTagNaming(unittest.TestCase):
    def test_devkit_keeps_bare_trunk_name(self):
        self.assertEqual(ar.tag_base("devkit", "A1_V_Φ9"), "A1_V_Φ9")

    def test_other_projects_get_prefix(self):
        self.assertEqual(ar.tag_base("writer", "A1_I_Φ3"), "writer/A1_I_Φ3")

    def test_next_tag_first_release(self):
        self.assertEqual(ar.next_tag("writer", "A1_I_Φ3", set()), "writer/A1_I_Φ3")

    def test_next_tag_increments(self):
        existing = {"writer/A1_I_Φ3", "writer/A1_I_Φ3.1", "writer/A1_I_Φ3.2"}
        self.assertEqual(ar.next_tag("writer", "A1_I_Φ3", existing), "writer/A1_I_Φ3.3")

    def test_next_tag_ignores_other_projects(self):
        """别的项目同名主干不能影响本项目的编号。"""
        existing = {"dircleaner/A1_I_Φ3", "dircleaner/A1_I_Φ3.7"}
        self.assertEqual(ar.next_tag("writer", "A1_I_Φ3", existing), "writer/A1_I_Φ3")

    def test_devkit_increment_matches_history(self):
        existing = {"A1_V_Φ9", "A1_V_Φ9.1", "A1_V_Φ9.2", "A1_V_Φ9.3"}
        self.assertEqual(ar.next_tag("devkit", "A1_V_Φ9", existing), "A1_V_Φ9.4")


class TestPlanDispatch(unittest.TestCase):
    def test_existing_trunk(self):
        targets, forced, _ = ar.plan_dispatch("writer", "A1_I_Φ3", "")
        self.assertEqual(targets, [("writer", "A1_I_Φ3", "manual")])
        self.assertIsNone(forced)

    def test_suffix_produces_forced_tag(self):
        _, forced, _ = ar.plan_dispatch("writer", "A1_I_Φ3", "2")
        self.assertEqual(forced, "writer/A1_I_Φ3.2")

    def test_missing_trunk_reports_error(self):
        targets, forced, reason = ar.plan_dispatch("writer", "A1_I_Φ999", "")
        self.assertEqual(targets, [])
        self.assertIsNone(forced)
        self.assertIn("找不到", reason)

    def test_archive_trunk_is_rejected(self):
        """归档目录不能通过手动 dispatch 发布。

        自动路径早就过滤了归档，但 plan_dispatch 之前只查 is_dir()，
        DISPATCH_TRUNK=A1_V_Φ9_fix-archive 能给归档发一个 Release。
        """
        targets, forced, reason = ar.plan_dispatch("devkit", "A1_V_Φ9_fix-archive", "")
        self.assertEqual(targets, [])
        self.assertIsNone(forced)
        self.assertIn("归档", reason)

    def test_dotdot_trunk_is_rejected(self):
        """`..` 能被 is_dir() 放行，必须靠名字校验挡住。"""
        for bad in ("..", ".", "../A1_V_Φ9", "a/b", "a\\b", ""):
            targets, forced, reason = ar.plan_dispatch("devkit", bad, "")
            self.assertEqual(targets, [], f"{bad!r} 不应通过")
            self.assertIsNone(forced)
            self.assertTrue(reason)

    def test_safe_trunk_name_helper(self):
        self.assertTrue(ar.is_safe_trunk_name("A1_V_Φ9"))
        self.assertTrue(ar.is_safe_trunk_name("writer"))
        for bad in ("..", ".", "", "a/b", "a\\b"):
            self.assertFalse(ar.is_safe_trunk_name(bad), f"{bad!r} 不应通过")


class TestArchiveDirsAreNotTrunks(unittest.TestCase):
    """归档目录（*_fix-archive/）不是主干，不参与发布。

    code/ 下除了主干活目录，还有冻结的归档层。若把归档当主干：
      · latest_trunk() 可能选中归档（它的 Φ 号与真主干并列），
        「只改索引页」那次推送就会给归档发 Release；
      · 改动归档文件本身会被判成「动了该主干」，同样发 Release。
    """

    def test_is_trunk_dir_rejects_archive(self):
        code = ar.code_dir("devkit")
        archives = [p for p in code.iterdir() if p.name.endswith("_fix-archive")]
        if not archives:
            self.skipTest("当前仓库没有归档目录")
        for p in archives:
            self.assertFalse(ar.is_trunk_dir(p), f"{p.name} 不应被当作主干")

    def test_is_trunk_dir_accepts_real_trunk(self):
        code = ar.code_dir("devkit")
        real = [p for p in code.iterdir() if p.is_dir() and not p.name.endswith("_fix-archive")]
        if not real:
            self.skipTest("当前仓库没有主干目录")
        for p in real:
            self.assertTrue(ar.is_trunk_dir(p), f"{p.name} 应被当作主干")

    def test_local_trunks_excludes_archives(self):
        for project in ar.local_projects():
            for trunk in ar.local_trunks(project):
                self.assertFalse(trunk.endswith("_fix-archive"), f"{project}/{trunk}")

    def test_latest_trunk_is_not_archive(self):
        """回归：A1_V_Φ9_fix-archive 与 A1_V_Φ9 并列时，最新主干必须是后者。"""
        original = ar.PROJECTS_DIR
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                tmp_root = Path(tmp)
                code = tmp_root / "demo" / "code"
                (code / "A1_V_Φ9").mkdir(parents=True)
                (code / "A1_V_Φ9_fix-archive").mkdir()
                ar.PROJECTS_DIR = tmp_root
                self.assertEqual(ar.latest_trunk("demo"), "A1_V_Φ9")
        finally:
            ar.PROJECTS_DIR = original

    def test_index_only_change_targets_real_trunk_not_archive(self):
        original = ar.PROJECTS_DIR
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                tmp_root = Path(tmp)
                code = tmp_root / "demo" / "code"
                (code / "A1_V_Φ9").mkdir(parents=True)
                (code / "A1_V_Φ9_fix-archive").mkdir()
                ar.PROJECTS_DIR = tmp_root
                targets, _ = ar.plan_auto([f("projects/demo/code/index.html")])
                self.assertEqual(targets, [])
        finally:
            ar.PROJECTS_DIR = original

    def test_latest_trunk_ranks_roman_before_phi(self):
        """回归：主线从 A1_V 递增到 A1_VI 后层号重置，A1_VI_Φ1 必须赢过 A1_V_Φ11。

        只按 Φ 数字排序会把 Φ1 当成最老的，导致「只改索引页」的推送
        把无功能更新发到已冻结的重构线上。
        """
        original = ar.PROJECTS_DIR
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                tmp_root = Path(tmp)
                code = tmp_root / "demo" / "code"
                (code / "A1_V_Φ11").mkdir(parents=True)
                (code / "A1_V_Φ9_Fix_Fix").mkdir()
                (code / "A1_VI_Φ1").mkdir()
                ar.PROJECTS_DIR = tmp_root
                self.assertEqual(ar.latest_trunk("demo"), "A1_VI_Φ1")
        finally:
            ar.PROJECTS_DIR = original

    def test_latest_trunk_same_phi_different_roman(self):
        """同一 Φ 号下，罗马数字更大的一代更新。"""
        original = ar.PROJECTS_DIR
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                tmp_root = Path(tmp)
                code = tmp_root / "demo" / "code"
                (code / "A1_V_Φ1").mkdir(parents=True)
                (code / "A1_VI_Φ1").mkdir()
                ar.PROJECTS_DIR = tmp_root
                self.assertEqual(ar.latest_trunk("demo"), "A1_VI_Φ1")
        finally:
            ar.PROJECTS_DIR = original

    def test_roman_value_parsing(self):
        self.assertEqual(ar.roman_value("I"), 1)
        self.assertEqual(ar.roman_value("V"), 5)
        self.assertEqual(ar.roman_value("VI"), 6)
        self.assertEqual(ar.roman_value("IX"), 9)
        self.assertEqual(ar.roman_value("XIV"), 14)
        self.assertEqual(ar.roman_value(""), 0)
        self.assertEqual(ar.roman_value("Z"), 0)

    def test_index_only_change_releases_nothing_even_with_new_roman_trunk(self):
        """索引页改动不再发布；此处确认即便存在新罗马主干也不会误发。"""
        original = ar.PROJECTS_DIR
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                tmp_root = Path(tmp)
                code = tmp_root / "demo" / "code"
                (code / "A1_V_Φ11").mkdir(parents=True)
                (code / "A1_VI_Φ1").mkdir()
                ar.PROJECTS_DIR = tmp_root
                targets, _ = ar.plan_auto([f("projects/demo/code/index.html")])
                self.assertEqual(targets, [])
        finally:
            ar.PROJECTS_DIR = original

    def test_archive_file_change_does_not_release_archive(self):
        original = ar.PROJECTS_DIR
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                tmp_root = Path(tmp)
                code = tmp_root / "demo" / "code"
                (code / "A1_V_Φ9").mkdir(parents=True)
                (code / "A1_V_Φ9_fix-archive").mkdir()
                ar.PROJECTS_DIR = tmp_root
                targets, _ = ar.plan_auto(
                    [f("projects/demo/code/A1_V_Φ9_fix-archive/deepseek_A1_V_Φ9_CN.html")]
                )
                # 归档不是主干，且索引页类改动不再发布 → 本次不发任何 Release
                self.assertEqual(targets, [])
        finally:
            ar.PROJECTS_DIR = original


class TestLocalProjects(unittest.TestCase):
    def test_returns_projects_with_code_dir(self):
        projects = ar.local_projects()
        self.assertIn("devkit", projects)
        self.assertIn("writer", projects)
        for p in projects:
            self.assertTrue(ar.code_dir(p).is_dir())

    def test_missing_projects_dir_returns_empty(self):
        original = ar.PROJECTS_DIR
        try:
            ar.PROJECTS_DIR = Path(original) / "__definitely_not_here__"
            self.assertEqual(ar.local_projects(), [])
        finally:
            ar.PROJECTS_DIR = original


class TestDraftFirstRelease(unittest.TestCase):
    """发布顺序必须是「建草稿 → 传附件 → 发布」。

    仓库开启了 GitHub 的 Immutable Releases：Release 一旦以 draft=false 创建，
    标签与附件就锁死，之后上传附件一律 HTTP 422。2026-11-06 就是这么产生了
    两个 0 附件的空 Release。这里钉住顺序与失败回滚行为。
    """

    def setUp(self):
        # 避开真实目录与网络：造一个只含一个交付物文件的项目结构
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        trunk = root / "demo" / "code" / "A1_X_Φ1"
        trunk.mkdir(parents=True)
        (trunk / "deepseek_A1_X_Φ1_CN.html").write_text("<html></html>", encoding="utf-8")
        self._orig_projects = ar.PROJECTS_DIR
        ar.PROJECTS_DIR = root

        self.calls: list[tuple] = []
        self.burned_tags: set[str] = set()
        self.release_ids: list[int] = []

    def tearDown(self):
        ar.PROJECTS_DIR = self._orig_projects
        self._tmp.cleanup()

    def _fake_api(self, method, url, token, payload=None):
        self.calls.append((method, url, payload))
        if method == "GET" and "/releases/tags/" in url:
            # 仓库里没有同名 Release（探测用）
            return 404, {"message": "Not Found"}
        if method == "GET":  # existing_tags
            return 200, []
        if method == "POST" and url.endswith("/git/refs"):
            return 201, {}
        if method == "POST" and url.endswith("/releases"):
            tag = payload.get("tag_name", "")
            # 模拟被不可变 Release 烧掉的标签名
            if tag in self.burned_tags:
                return 422, {
                    "message": "Validation Failed",
                    "errors": [
                        {
                            "resource": "Release",
                            "code": "custom",
                            "field": "tag_name",
                            "message": "tag_name was used by an immutable release",
                        }
                    ],
                }
            self.release_ids.append(len(self.release_ids) + 1000)
            return 201, {"id": self.release_ids[-1]}
        if method == "PATCH":  # 发布草稿
            return 200, {}
        if method == "DELETE":
            return 204, None
        return 200, {}

    def _run(self, upload_ok: bool = True, forced_tag: str | None = None):
        with mock.patch.object(ar, "api", side_effect=self._fake_api), mock.patch.object(
            ar, "upload_asset", return_value=upload_ok
        ), mock.patch.object(ar, "build_notes", return_value="notes"):
            return ar.release_trunk(
                "o/r", "t", "demo", "A1_X_Φ1", "abc123", "changed", forced_tag
            )

    def test_create_release_as_draft(self):
        self.assertTrue(self._run(upload_ok=True))
        create = next(c for c in self.calls if c[0] == "POST" and c[1].endswith("/releases"))
        self.assertIs(create[2]["draft"], True, "必须建草稿，否则附件锁死")

    def test_publish_after_upload(self):
        self.assertTrue(self._run(upload_ok=True))
        methods = [c[0] for c in self.calls]
        self.assertIn("PATCH", methods)
        # PATCH（发布）必须发生在创建 Release 之后
        patch_idx = methods.index("PATCH")
        create_idx = next(
            i
            for i, c in enumerate(self.calls)
            if c[0] == "POST" and c[1].endswith("/releases")
        )
        self.assertGreater(patch_idx, create_idx)
        self.assertEqual(self.calls[patch_idx][2], {"draft": False})

    def test_upload_failure_rolls_back_release_and_tag(self):
        self.assertFalse(self._run(upload_ok=False))
        deletes = [c for c in self.calls if c[0] == "DELETE"]
        self.assertTrue(deletes, "上传失败必须回滚，不能留空壳 Release")
        urls = " ".join(c[1] for c in deletes)
        self.assertIn("/releases/", urls)
        self.assertIn("refs/tags/", urls)
        self.assertNotIn("PATCH", [c[0] for c in self.calls], "失败时不得发布")

    def test_burned_tag_name_auto_bumps_suffix(self):
        """标签名被不可变 Release 占用时，自动换下一个后缀重试。

        2026-11-06 实测：persona/A1_II_Φ11 发布过又删掉后，同名再也建不了
        Release（422 tag_name was used by an immutable release）。若脚本不
        自动跳后缀，此后每次给该主干发版都会失败。
        """
        self.burned_tags = {"demo/A1_X_Φ1"}
        self.assertTrue(self._run())
        tags = [
            c[2]["tag_name"]
            for c in self.calls
            if c[0] == "POST" and c[1].endswith("/releases")
        ]
        self.assertEqual(tags, ["demo/A1_X_Φ1", "demo/A1_X_Φ1.1"])

    def test_burned_tag_with_forced_name_reports_error(self):
        """手动指定的标签名被占用时不擅自改名，报错让人决定。"""
        self.burned_tags = {"demo/A1_X_Φ1.7"}
        self.assertFalse(self._run(forced_tag="demo/A1_X_Φ1.7"))
        tags = [
            c[2]["tag_name"]
            for c in self.calls
            if c[0] == "POST" and c[1].endswith("/releases")
        ]
        self.assertEqual(tags, ["demo/A1_X_Φ1.7"], "手动指定名字不得被悄悄替换")


class TestTestBucket(unittest.TestCase):
    """测试版（projects/<项目>/test/）与正式版（code/）必须完全隔离。"""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "demo" / "code" / "A1_V_Φ9").mkdir(parents=True)
        (self.root / "demo" / "test" / "A1_V_Φ9_Test1").mkdir(parents=True)
        self._orig = ar.PROJECTS_DIR
        ar.PROJECTS_DIR = self.root

    def tearDown(self):
        ar.PROJECTS_DIR = self._orig
        self.tmp.cleanup()

    def test_scan_test_bucket_only(self):
        out = ar.scan_changes(
            [f("projects/demo/test/A1_V_Φ9_Test1/deepseek_x.html")], bucket="test"
        )
        self.assertEqual(out["demo"]["trunks"], ["A1_V_Φ9_Test1"])

    def test_test_bucket_ignores_code_paths(self):
        """bucket=test 时，code/ 下的改动不应被收进来（桶隔离）。"""
        out = ar.scan_changes(
            [f("projects/demo/code/A1_V_Φ9/deepseek_x.html")], bucket="test"
        )
        self.assertEqual(out, {})

    def test_code_bucket_ignores_test_paths(self):
        out = ar.scan_changes(
            [f("projects/demo/test/A1_V_Φ9_Test1/deepseek_x.html")], bucket="code"
        )
        self.assertEqual(out, {})

    def test_test_index_html_not_released(self):
        out = ar.scan_changes(
            [f("projects/demo/test/A1_V_Φ9_Test1/index.html")], bucket="test"
        )
        self.assertEqual(out, {})

    def test_plan_auto_emits_test_mode(self):
        targets, reason = ar.plan_auto(
            None,
            [f("projects/demo/test/A1_V_Φ9_Test1/deepseek_x.html")],
        )
        self.assertEqual(targets, [("demo", "A1_V_Φ9_Test1", "test")])
        self.assertIn("测试版", reason)

    def test_plan_auto_code_only_does_not_emit_test(self):
        """只改 code/ 时只出正式版目标，不会顺带产出 test 目标。"""
        targets, _ = ar.plan_auto(
            [f("projects/demo/code/A1_V_Φ9/deepseek_x.html")]
        )
        self.assertEqual(targets, [("demo", "A1_V_Φ9", "changed")])

    def test_same_push_emits_both_buckets(self):
        """同一次推送若同时改了 code/ 与 test/，两个桶各出一个目标。

        发布按「改了哪个目录」判断，与分支无关——这就是为什么不需要
        额外的 test 分支。
        """
        files = [
            f("projects/demo/code/A1_V_Φ9/deepseek_x.html"),
            f("projects/demo/test/A1_V_Φ9_Test1/deepseek_y.html"),
        ]
        targets, _ = ar.plan_auto(files, files)
        self.assertEqual(
            sorted(targets),
            sorted([("demo", "A1_V_Φ9", "changed"), ("demo", "A1_V_Φ9_Test1", "test")]),
        )

    def test_test_dir_missing_version_skipped(self):
        targets, _ = ar.plan_auto(
            None, [f("projects/demo/test/NO_SUCH/deepseek_x.html")]
        )
        self.assertEqual(targets, [])

    def test_test_tag_base_has_project_segment(self):
        """测试版标签统一带 test/<项目>/ 前缀，不与正式标签撞名。"""
        self.assertEqual(ar.tag_base_test("devkit", "A1_VI_Φ1_Test1"),
                         "test/devkit/A1_VI_Φ1_Test1")
        self.assertNotEqual(ar.tag_base_test("devkit", "A1_VI_Φ1"),
                            ar.tag_base("devkit", "A1_VI_Φ1"))

    def test_dispatch_test_kind_ok(self):
        targets, forced, reason = ar.plan_dispatch(
            "demo", "A1_V_Φ9_Test1", "", kind="test"
        )
        self.assertEqual(targets, [("demo", "A1_V_Φ9_Test1", "test")])
        self.assertIsNone(forced)
        self.assertIn("测试版", reason)

    def test_dispatch_test_kind_missing_dir(self):
        targets, _, reason = ar.plan_dispatch(
            "demo", "NO_SUCH_Test1", "", kind="test"
        )
        self.assertEqual(targets, [])
        self.assertIn("找不到测试版", reason)

    def test_dispatch_code_kind_still_rejects_archive(self):
        (self.root / "demo" / "code" / "A1_V_Φ9_fix-archive").mkdir()
        targets, _, reason = ar.plan_dispatch("demo", "A1_V_Φ9_fix-archive", "")
        self.assertEqual(targets, [])
        self.assertIn("归档", reason)


class TestChangedPathsNetSemantics(unittest.TestCase):
    """changed_paths 必须返回「净改动」，且取证失败不能静默。

    回归点：
      · 同一文件在某提交里新增、后续提交里删除，净 diff 里不该出现
        （否则会给没变化的主干多发一个不可撤回的 Release）。
      · 逐 commit 取证失败若返回空列表，main 会绿色退出并漏发。
    """

    def _mock_api(self, compare, commit_files):
        from unittest import mock
        def fake(method, url, token, payload=None):
            if "/compare/" in url:
                return 200, compare
            for sha, files in commit_files.items():
                if f"/commits/{sha}" in url:
                    if files is None:
                        return 0, {"network_error": "x"}
                    return 200, {"files": files}
            return 200, {}
        return mock.patch.object(ar, "api", side_effect=fake)

    def test_added_then_removed_cancels_out(self):
        big = [{"filename": f"f{i}.html", "status": "added"} for i in range(300)]
        with self._mock_api(
            {"commits": [{"sha": "a"}, {"sha": "b"}], "files": big},
            {"a": [{"filename": "projects/writer/code/A1_I_Φ6/x.html", "status": "added"}],
             "b": [{"filename": "projects/writer/code/A1_I_Φ6/x.html", "status": "removed"}]},
        ):
            files = ar.changed_paths("r", "t", "b1", "a2")
        names = [f["filename"] for f in (files or [])]
        self.assertNotIn("projects/writer/code/A1_I_Φ6/x.html", names)

    def test_small_diff_uses_compare_net_files(self):
        small = [{"filename": "projects/writer/code/A1_I_Φ6/y.html", "status": "modified"}]
        with self._mock_api({"commits": [{"sha": "a"}, {"sha": "b"}], "files": small}, {}):
            files = ar.changed_paths("r", "t", "b1", "a2")
        self.assertEqual([f["filename"] for f in files], ["projects/writer/code/A1_I_Φ6/y.html"])

    def test_commit_fetch_failure_returns_none(self):
        big = [{"filename": f"f{i}.html", "status": "added"} for i in range(300)]
        with self._mock_api(
            {"commits": [{"sha": "a"}, {"sha": "b"}], "files": big},
            {"a": [{"filename": "z.html", "status": "modified"}], "b": None},
        ):
            self.assertIsNone(ar.changed_paths("r", "t", "b1", "a2"))

    def test_truncated_commits_returns_none(self):
        big = [{"filename": f"f{i}.html", "status": "added"} for i in range(300)]
        with self._mock_api({"commits": [{"sha": "a"}], "files": big, "total_commits": 250}, {}):
            self.assertIsNone(ar.changed_paths("r", "t", "b1", "a2"))


class TestApiErrorHandling(unittest.TestCase):
    """api() 必须把网络层错误折算成「0 + 说明」，而不是抛栈。

    回归点：此前只捕 HTTPError，URLError / 超时 / 非 JSON 响应会让调用方
    在 create_tag 之后崩溃，留下草稿与孤儿标签。
    """

    def _call_with(self, side_effect):
        with mock.patch.object(ar.urllib.request, "urlopen", side_effect=side_effect):
            return ar.api("GET", "https://example.invalid/x", "t")

    def test_urlerror_becomes_status_zero(self):
        status, data = self._call_with(ar.urllib.error.URLError("proxy 502"))
        self.assertEqual(status, 0)
        self.assertIn("network_error", data)

    def test_timeout_becomes_status_zero(self):
        status, data = self._call_with(TimeoutError("timed out"))
        self.assertEqual(status, 0)
        self.assertIn("network_error", data)

    def test_http_error_still_returns_status(self):
        err = ar.urllib.error.HTTPError(
            "https://example.invalid/x", 404, "Not Found", {}, None
        )
        err.read = lambda: b'{"message":"Not Found"}'
        status, data = self._call_with(err)
        self.assertEqual(status, 404)
        self.assertEqual(data["message"], "Not Found")


class TestHasReleaseForTag(unittest.TestCase):
    """_has_release_for_tag 必须是三态：True / False / None。

    回归点：此前 `status == 200`，任何非 200（含 5xx、网络错误）都被当成
    「没有 Release」，随后走上删标签分支，可能删掉别人的标签。
    """

    def _call(self, status):
        with mock.patch.object(ar, "api", return_value=(status, {})):
            return ar._has_release_for_tag("r", "t", "tag")

    def test_200_is_true(self):
        self.assertIs(self._call(200), True)

    def test_404_is_false(self):
        self.assertIs(self._call(404), False)

    def test_500_is_none(self):
        self.assertIsNone(self._call(500))

    def test_network_failure_is_none(self):
        self.assertIsNone(self._call(0))


class TestMainLoopTargetGuard(unittest.TestCase):
    """主循环按桶检查目标目录存在。

    回归点（PR #100 遗留）：这里曾写死 `code_dir(project) / trunk`，
    测试版目标（在 test/ 下）一律被打印「不存在，跳过」，release_trunk
    根本不会被调用——测试版 Release 永远发不出来，且日志看起来像正常跳过。
    """

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "demo" / "test" / "A1_V_Φ9_Test1").mkdir(parents=True)
        (self.root / "demo" / "test" / "A1_V_Φ9_Test1" / "deepseek_x.html").write_text(
            "x", encoding="utf-8"
        )
        self._orig = ar.PROJECTS_DIR
        ar.PROJECTS_DIR = self.root

    def tearDown(self):
        ar.PROJECTS_DIR = self._orig
        self.tmp.cleanup()

    def test_test_target_reaches_release_trunk(self):
        calls = []

        def fake_release(repo, token, project, trunk, sha, mode, forced_tag):
            calls.append((project, trunk, mode))
            return True

        with mock.patch.dict("os.environ", {
                "GITHUB_REPOSITORY": "r", "GITHUB_TOKEN": "t",
                "AFTER_SHA": "sha", "BEFORE_SHA": "", "DISPATCH_TRUNK": "",
        }), mock.patch.object(
            ar, "plan_auto",
            return_value=([("demo", "A1_V_Φ9_Test1", "test")], "x")
        ), mock.patch.object(ar, "release_trunk", side_effect=fake_release):
            rc = ar.main()

        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("demo", "A1_V_Φ9_Test1", "test")],
                         "测试版目标必须真的进入 release_trunk")

    def test_missing_test_dir_is_skipped(self):
        calls = []
        with mock.patch.dict("os.environ", {
                "GITHUB_REPOSITORY": "r", "GITHUB_TOKEN": "t",
                "AFTER_SHA": "sha", "BEFORE_SHA": "", "DISPATCH_TRUNK": "",
        }), mock.patch.object(
            ar, "plan_auto",
            return_value=([("demo", "NO_SUCH_Test1", "test")], "x")
        ), mock.patch.object(
            ar, "release_trunk",
            side_effect=lambda *a: calls.append(a) or True
        ):
            rc = ar.main()
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [])


class TestReleasePrereleaseFlag(unittest.TestCase):
    """测试版 Release 必须是 prerelease，正式版不能是。"""

    def _capture(self, mode):
        captured = {}

        def fake_api(method, url, token, payload=None):
            if url.endswith("/releases"):
                captured.update(payload or {})
                return 500, None      # 失败即返回，只为拿到 payload
            return 200, {}

        with mock.patch.object(ar, "create_tag", return_value=True), \
             mock.patch.object(ar, "api", side_effect=fake_api):
            ar._release_one("r", "t", "devkit", "A1_VI_Φ1", "tag", "sha", mode, [])
        return captured

    def test_test_mode_is_prerelease_with_prefix(self):
        p = self._capture("test")
        self.assertTrue(p.get("prerelease"))
        self.assertTrue(p.get("name", "").startswith("【test】"))

    def test_changed_mode_is_not_prerelease(self):
        p = self._capture("changed")
        self.assertFalse(p.get("prerelease"))
        self.assertFalse(p.get("name", "").startswith("【test】"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
