#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为行为测试定位「当前主线」的产品文件，避免在脚本里写死版本号。

此前 `devkit_logic_test.py` / `share_image_test.py` / `start_prompt_test.py` /
`snapshot_other_test.py` 都把默认目标写死成某个具体版本文件。主线一升级，
这些测试要么直接报「找不到目标文件」（devkit），要么继续测旧版本而浑然不觉
（persona 的三个脚本）——后者更危险：测试一直是绿的，但它测的已经不是线上
那份代码了。

本模块按以下规则选出目标文件（全部基于磁盘实际内容，不读任何配置）：

  1. 只在 `projects/<项目>/code/` 下找，跳过 `*_fix-archive/` 归档。
  2. 主干按「罗马数字 → Φ 数字 → 字典序」排序取最大，与
     `auto_release.trunk_sort_key` 同一口径。
  3. 该主干目录下若有多个 `deepseek_*.html`，按以下优先级取一个：
     ① 不带皮肤后缀的默认款（`deepseek_<主干>_CN.html` 或 `deepseek_<主干>.html`）
     ② 否则取字典序最小的那个
  4. 找不到时返回 None，调用方自行决定报错还是跳过。

这样主线升级（新增 `A1_VI_Φ2/`）后，测试会自动指向新版本，不需要改脚本。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
PHI_RE = re.compile(r"Φ(\d+)")
ARCHIVE_SUFFIX = "_fix-archive"


def _roman_value(token: str) -> int:
    """把 IVX 这类罗马数字转成整数；非法输入返回 0。"""
    total = 0
    prev = 0
    for ch in reversed(token.upper()):
        v = ROMAN_VALUES.get(ch, 0)
        total += -v if v < prev else v
        prev = max(prev, v)
    return total


def _trunk_sort_key(name: str) -> tuple[int, int, str]:
    """主干的排序键：先比罗马数字，再比 Φ 数字，最后字典序兜底。

    与 `auto_release.trunk_sort_key` 保持同一口径——那边是给发布用的，
    这里是给测试用的，两边选出的「最新主干」必须一致，否则会出现
    「发布的是一版、测的是另一版」。
    """
    parts = name.split("_")
    roman = _roman_value(parts[1]) if len(parts) > 1 else 0
    m = PHI_RE.search(name)
    phi = int(m.group(1)) if m else 0
    return (roman, phi, name)


def list_trunks(project: str) -> list[str]:
    """列出项目的全部正式主干（跳过归档），按从旧到新排序。"""
    base = ROOT / "projects" / project / "code"
    if not base.is_dir():
        return []
    return sorted(
        (p.name for p in base.iterdir()
         if p.is_dir() and not p.name.endswith(ARCHIVE_SUFFIX)),
        key=_trunk_sort_key,
    )


def latest_trunk(project: str) -> str | None:
    trunks = list_trunks(project)
    return trunks[-1] if trunks else None


def default_product(project: str, trunk: str | None = None) -> Path | None:
    """返回项目最新主干下的默认款产品文件；找不到返回 None。"""
    trunk = trunk or latest_trunk(project)
    if not trunk:
        return None
    base = ROOT / "projects" / project / "code" / trunk
    if not base.is_dir():
        return None
    files = sorted(base.glob("deepseek_*.html"))
    if not files:
        return None
    # 优先挑不带皮肤后缀的默认款
    for f in files:
        stem = f.stem.removeprefix("deepseek_")
        if stem in (trunk, f"{trunk}_CN"):
            return f
    return files[0]


def resolve(project: str, env_value: str | None = None) -> Path | None:
    """统一入口：环境变量优先，否则自动定位最新主干的默认款。"""
    if env_value:
        return Path(env_value)
    return default_product(project)


if __name__ == "__main__":
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for proj in ("devkit", "writer", "persona", "dircleaner", "submerge-pro"):
        trunk = latest_trunk(proj)
        target = default_product(proj)
        print(f"{proj:14} 最新主干={trunk or '(无)':22} 默认款={target.relative_to(ROOT).as_posix() if target else '(无)'}")
