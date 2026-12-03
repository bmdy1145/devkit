#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DevKit HTML 运行时冒烟测试。

version_guard.py 只做静态检查：版本号是否一致、脚本能否被解析。它抓不到
"语法没错但一跑就报错"的问题——例如访问了不存在的 DOM 元素、变量未定义、
初始化流程抛异常。

本脚本用无头浏览器逐个打开 code/ 下的版本文件，检查：

  1. 控制台没有 Uncaught / SyntaxError / TypeError / ReferenceError
  2. <body> 带上了类名（说明初始化脚本跑到了设置主题那一步）
  3. 页面有非空 <title>

偶发卡死：页面会外链 Google Fonts，若请求挂住，`--virtual-time-budget`
会一直等下去，单文件可卡满 120 秒的子进程超时。这在 CI 上实测出现过
（同一文件重跑即过）。处理方式：超时后重跑一次，仍超时才判失败；
并对 Chrome 加 `--disable-dev-shm-usage`——CI 容器 /dev/shm 只有 64MB，
大页面下浏览器容易因共享内存不足而卡住。

用法：
    本地： python3 .github/scripts/smoke_test.py
          浏览器不在 PATH 时用 CHROME_BIN 指定，例如：
          CHROME_BIN="/c/Program Files/Google/Chrome/Application/chrome.exe" python3 .github/scripts/smoke_test.py
    CI  ： 由 .github/workflows/repo-checks.yml 调用

退出码：0 = 通过；1 = 有文件未通过或找不到浏览器。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def discover_app_files() -> list[Path]:
    """自动发现全部项目的应用文件：projects/<项目>/code/<主干>/deepseek_*.html。

    此前 devkit 走 glob、其余项目用 OTHER_APPS 白名单手工登记——每发一个
    新版本都要记得来改名单，漏改就等于新版本不进冒烟（Writer Φ5 就漏过
    一次）。改为按目录结构自动发现后新增版本零维护。
    文件名前缀 deepseek_ 是全仓库版本文件的既定惯例，不会误收导航页。
    """
    seen: set[Path] = set()
    for pattern in (
        "projects/*/code/*/deepseek_*.html",   # 正式交付物
        "projects/*/test/*/deepseek_*.html",   # 测试版（同样要冒烟）
    ):
        for path in sorted(ROOT.glob(pattern)):
            seen.add(path.resolve())
    return sorted(seen)

ERROR_RE = re.compile(r"CONSOLE.*?(Uncaught|SyntaxError|TypeError|ReferenceError)")
BODY_RE = re.compile(r'<body[^>]*\bclass="([^"]*)"', re.I)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.I | re.S)

VIRTUAL_TIME_BUDGET = "6000"
WAIT_FOR_OUTPUT_SECONDS = 30
MAX_WORKERS = 4   # 同时跑的 Chrome 数量；再大容易抢 CPU / 共享内存
SUBPROCESS_TIMEOUT_SECONDS = 120
MAX_ATTEMPTS = 2

problems: list[str] = []
warnings: list[str] = []


def find_browser() -> str | None:
    override = os.environ.get("CHROME_BIN")
    if override and Path(override).exists():
        return override
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def wait_for_output(dom_file: Path, deadline_seconds: int) -> None:
    """等待子进程把 DOM 写完。

    在 Windows 上 chrome.exe 是启动器，可能在真正的浏览器进程产出输出之前
    就返回，于是 subprocess.run 结束时文件还是空的。轮询到有内容为止。
    """
    deadline = time.time() + deadline_seconds
    while time.time() < deadline:
        try:
            if dom_file.stat().st_size > 0:
                return
        except OSError:
            pass
        time.sleep(0.3)


def run_one(browser: str, path: Path, rel: str) -> None:
    # 用 as_uri() 而不是手工拼 file:// 加 quote：手工拼会把 Windows 的盘符
    # 冒号也编码成 %3A，URL 失效后浏览器会打开新标签页，检查随之误判。
    url = path.as_uri()

    # 用文件重定向而不是管道：Windows 上管道会在启动器退出时被判定结束，
    # 真正的内容还没写进来。临时目录容忍清理失败——浏览器进程可能仍持有句柄。
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        dom_file = Path(tmp) / "dom.html"
        err_file = Path(tmp) / "err.txt"
        # 每个实例必须用独立的 user-data-dir：并发跑 4 个 Chrome 时若共享
        # 默认 profile，SingletonLock 会让后启动的实例失败或挂住（偶发红）。
        profile_dir = Path(tmp) / "chrome-profile"
        with open(dom_file, "w", encoding="utf-8") as df, open(
            err_file, "w", encoding="utf-8"
        ) as ef:
            subprocess.run(
                [
                    browser,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--user-data-dir=" + str(profile_dir),
                    # CI 容器 /dev/shm 默认仅 64MB，大页面下 Chrome 会卡住
                    "--disable-dev-shm-usage",
                    "--virtual-time-budget=" + VIRTUAL_TIME_BUDGET,
                    "--enable-logging=stderr",
                    "--dump-dom",
                    url,
                ],
                stdout=df,
                stderr=ef,
                timeout=SUBPROCESS_TIMEOUT_SECONDS,
            )
        wait_for_output(dom_file, WAIT_FOR_OUTPUT_SECONDS)
        dom_text = dom_file.read_text(encoding="utf-8", errors="replace")
        stderr_text = err_file.read_text(encoding="utf-8", errors="replace")

    console_errors = ERROR_RE.findall(stderr_text)
    if console_errors:
        first = ERROR_RE.search(stderr_text)
        snippet = first.group(0) if first else "未知错误"
        problems.append(f"{rel}：控制台报错 {len(console_errors)} 处，首条：{snippet[:160]}")
        return

    if not dom_text.strip():
        problems.append(f"{rel}：等待 {WAIT_FOR_OUTPUT_SECONDS} 秒后仍未取到页面内容")
        return

    # 版本文件要求 <body> 带上主题类名（说明初始化脚本跑到了设置主题那一步）；
    # 导航页是静态页，本来就没有类名，只要求 <body> 存在。
    # 版本文件的命名固定为 deepseek_*.html，其余都是导航/站点页。
    # 注意：writer 的 body 类名是静态写死的，这一项对它只能算弱检查；
    # 真正兜底的是上面的控制台报错检测。
    # submerge-pro 的 A1_II_Φ10 两个历史版本不给 body 设类名（皮肤逻辑不同），
    # 只对这一代跳过类名检查；Φ11 起的 9 个主题变体与九合一版都带
    # body.skin-* 类，需照常校验，避免主题层回归被漏掉。
    is_nav = not path.name.startswith("deepseek_")
    skip_body_class = (
        "submerge-pro" in path.parts and "A1_II_Φ10" in path.parts
    )
    body = BODY_RE.search(dom_text)
    if is_nav or skip_body_class:
        if not re.search(r"<body\b", dom_text):
            problems.append(f"{rel}：找不到 <body> 标签")
    elif not body:
        problems.append(f"{rel}：找不到带类名的 <body> 标签")
    elif not body.group(1).strip():
        problems.append(f"{rel}：<body> 没有类名，初始化脚本可能未执行到设置主题那一步")

    title = TITLE_RE.search(dom_text)
    if not title or not title.group(1).strip():
        problems.append(f"{rel}：<title> 为空")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    browser = find_browser()
    if browser is None:
        print("[问题] 找不到 Chrome / Chromium。用 CHROME_BIN 指定浏览器路径后重试。")
        return 1

    # 除版本文件外，也覆盖三层导航页（落地页、code/ 目录页、各主干目录页）。
    # 导航页此前不在覆盖范围内，但它们是访客的实际入口，改坏了同样致命。
    # 版本文件按目录结构自动发现（见 discover_app_files）；
    # 导航页覆盖全部项目，不只 devkit。
    files = discover_app_files()
    for nav in sorted(ROOT.glob("projects/*/code/*/index.html")):
        if nav.exists() and nav not in files:
            files.append(nav)
    # 各项目的 code/ 目录页与项目落地页
    for nav in sorted(ROOT.glob("projects/*/code/index.html")):
        if nav not in files:
            files.append(nav)
    for nav in sorted(ROOT.glob("projects/*/index.html")):
        if nav not in files:
            files.append(nav)
    # 测试版导航页：站点总入口、各项目测试页、项目 test/ 目录页、版本目录页
    for pattern in (
        "test/index.html",
        "test/*/index.html",
        "projects/*/test/index.html",
        "projects/*/test/*/index.html",
    ):
        for nav in sorted(ROOT.glob(pattern)):
            if nav not in files:
                files.append(nav)
    # 根导航页：项目选择台与 404
    for nav in (
        ROOT / "index.html",
        ROOT / "404.html",
    ):
        if nav.exists() and nav not in files:
            files.append(nav)
    if not files:
        print("[问题] 没有找到任何可测的 HTML 文件。")
        return 1

    print(f"使用浏览器：{browser}（并发 {MAX_WORKERS}）")

    def run_file(path: Path) -> tuple[Path, int]:
        """返回 (path, timeouts)；timeouts 为本文件重试次数。"""
        rel = path.relative_to(ROOT).as_posix()
        timeouts = 0
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                run_one(browser, path, rel)
                return path, timeouts
            except subprocess.TimeoutExpired:
                timeouts = attempt
                if attempt < MAX_ATTEMPTS:
                    # 偶发卡死：外链字体请求挂住时虚拟时间预算会一直等。
                    # 重跑一次，成功即视为通过。
                    continue
                problems.append(
                    f"{rel}：打开超时（连续 {MAX_ATTEMPTS} 次超过 "
                    f"{SUBPROCESS_TIMEOUT_SECONDS} 秒）"
                )
                return path, timeouts
        return path, timeouts

    # 单个页面约 1.5-2.8 秒，几乎全耗在 Chrome 冷启动；串行跑 186 个要
    # 8-9 分钟。用有上限的线程池并发，4 个 Chrome 进程能把总耗时压到
    # 约四分之一，又不至于抢光 CPU / 共享内存。
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(run_file, path): path for path in files}
        for future in as_completed(futures):
            _, timeouts = future.result()   # run_file 内部已把问题写进 problems
            if timeouts and timeouts < MAX_ATTEMPTS:
                warnings.append(
                    f"{futures[future].relative_to(ROOT).as_posix()}："
                    f"第 {timeouts} 次打开超时、重跑通过（偶发，未计入失败）"
                )

    for p in problems:
        print(f"[问题] {p}")
    for w in warnings:
        print(f"[告警] {w}")

    print()
    print(f"冒烟测试完成：{len(files)} 个文件，{len(problems)} 个问题，{len(warnings)} 条告警。")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
