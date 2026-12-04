#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`label_pr.py` 路径→标签规则的回归测试。

触发这次补测的问题：PR #102 同时改了 `MAINTENANCE.md`（文档）与一批
`.github/scripts/`、`.github/workflows/`（CI），但 `MAINTENANCE.md` 不在
`RULES` 里，会被归进 `area:other`；叠加正文没更新，最终 PR 看起来「只有 Docs」。

本测试锁定三类行为：
  1. 每个仓库实际存在的顶层文件/目录都能命中一个具体标签，不掉进 `area:other`；
  2. 多桶路径能同时产出多个标签（不再只反映第一个命中的桶）；
  3. 未知路径仍然兜底成 `area:other`，提醒有新目录需要纳管。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import label_pr  # noqa: E402


class TestLabelsFor(unittest.TestCase):
    def test_maintenance_md_is_docs(self) -> None:
        # 本次修复的核心：维护日志属于文档，之前漏掉会落进 area:other。
        self.assertEqual(label_pr.labels_for(["MAINTENANCE.md"]), ["area:docs"])

    def test_readme_and_claude_md_are_docs(self) -> None:
        for name in ("README.md", "README.en.md", "CLAUDE.md", "SECURITY.md", "LICENSE"):
            self.assertEqual(label_pr.labels_for([name]), ["area:docs"], name)

    def test_scripts_and_workflows_are_ci(self) -> None:
        self.assertEqual(
            label_pr.labels_for([".github/scripts/auto_release.py"]), ["area:ci"]
        )
        self.assertEqual(
            label_pr.labels_for([".github/workflows/repo-checks.yml"]), ["area:ci"]
        )

    def test_docs_plus_ci_yields_both(self) -> None:
        # PR #102 的真实形状：日志文档 + 脚本修复，必须两个标签都在。
        labels = label_pr.labels_for(
            [
                "MAINTENANCE.md",
                ".github/scripts/auto_release.py",
                ".github/workflows/release-on-main.yml",
            ]
        )
        self.assertEqual(labels, ["area:docs", "area:ci"])

    def test_project_code_and_test_paths(self) -> None:
        self.assertEqual(
            label_pr.labels_for(["projects/persona/code/A1_II_Φ15/deepseek_x.html"]),
            ["area:persona"],
        )
        self.assertEqual(
            label_pr.labels_for(["projects/persona/test/A1_II_Φ15_Test1/deepseek_x.html"]),
            ["area:persona"],
        )

    def test_top_level_test_dir(self) -> None:
        # `test/` 规则必须排在 `projects/` 之前且能独立命中。
        self.assertEqual(label_pr.labels_for(["test/index.html"]), ["area:test"])

    def test_docs_dir(self) -> None:
        self.assertEqual(label_pr.labels_for(["docs/branching.md"]), ["area:docs"])

    def test_unknown_path_falls_back(self) -> None:
        self.assertEqual(label_pr.labels_for(["cases/misc.txt"]), ["area:other"])

    def test_empty_paths_falls_back(self) -> None:
        self.assertEqual(label_pr.labels_for([]), ["area:other"])

    def test_dedup_across_many_files(self) -> None:
        labels = label_pr.labels_for(
            [
                ".github/scripts/a.py",
                ".github/scripts/b.py",
                ".github/workflows/c.yml",
            ]
        )
        self.assertEqual(labels, ["area:ci"])


class TestRulesCoverage(unittest.TestCase):
    """每个标签都必须在 LABEL_META 里有颜色和描述，否则 ensure_label 会建灰标。"""

    def test_every_rule_label_has_meta(self) -> None:
        for _, label in label_pr.RULES:
            self.assertIn(label, label_pr.LABEL_META, label)

    def test_fallback_has_meta(self) -> None:
        self.assertIn(label_pr.FALLBACK_LABEL, label_pr.LABEL_META)


if __name__ == "__main__":
    unittest.main()
