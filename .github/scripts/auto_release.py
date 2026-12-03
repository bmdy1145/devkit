#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""main 一更新就自动发布（多项目）。

每次推送到 main，按项目分别判定、分别发布：

  · 仓库里每个 projects/<项目>/code/ 都是一个独立的交付项目
  · 本次推送改动了哪个项目的哪个主干（code/<主干>/ 下的交付物文件），就给
    「该项目 · 该主干」发一个 Release
  · 索引页（任意层级的 index.html）、目录页、README 这类非交付物改动
    **不触发任何 Release**——它们不是产物（2026-11-21 起；此前会给最新
    主干发一个「无功能更新」的 Release，一次纯文案改动就能烧掉一批标签名）
  · 哪个项目都没动到交付物（纯文档 / CI / 索引页改动），不发任何 Release，
    只打印说明
  · 标签命名：DevKit 沿用裸主干名（A1_VI_Φ1、A1_VI_Φ1.1……）；
    其他项目加项目前缀避免撞名（writer/A1_I_Φ6、writer/A1_I_Φ6.1……）。
    DevKit 用裸名是为了不打乱已有标签的历史。

为什么必须按项目区分：发布脚本原本写死 projects/devkit，于是改 Writer 时
被判定为「没动交付物」，退化成给最新的 DevKit 主干发一个「无功能更新」的
Release——标签名是 DevKit 的，内容却是 Writer 的提交。这也是「未动主干
就不发版」这条规则后来能成立的前提。

为什么先建草稿再发布：仓库开启了 GitHub 的 Immutable Releases（发布后标签与
附件都不可改动）。若按「直接建正式 Release → 再传附件」的顺序，创建那一刻
Release 就已发布并锁定，随后每次上传附件都返回 HTTP 422，结果是「Release
建出来了，附件 0/N」。2026-11-06 persona/A1_II_Φ11 与 persona/A1_II_Φ10_Fix.1
两个空 Release 就是这么来的。正确顺序是：建**草稿** → 传附件 → 再改为发布。
失败时回滚草稿与标签，不留空壳。

用法（由 .github/workflows/release-on-main.yml 调用）：
    GITHUB_REPOSITORY=... GITHUB_TOKEN=... BEFORE_SHA=... AFTER_SHA=... \\
        python3 .github/scripts/auto_release.py

手动补发：
    DISPATCH_PROJECT=writer DISPATCH_TRUNK=A1_I_Φ2 DISPATCH_SUFFIX=1 ...

退出码：0 = 成功；1 = 出错。
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_release_notes import build_notes  # noqa: E402

API = "https://api.github.com"
UPLOAD_API = "https://uploads.github.com"
ZERO_SHA = "0" * 40

ROOT = Path(__file__).resolve().parents[2]
PROJECTS_DIR = ROOT / "projects"
# DevKit 是仓库的主项目，标签历史上一直是裸主干名，不加前缀
DEVKIT = "devkit"
PHI_RE = re.compile(r"Φ(\d+)")
ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def api(method: str, url: str, token: str, payload: dict | None = None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "devkit-auto-release")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, (json.loads(body) if body.strip() else None)
    except urllib.error.HTTPError as e:
        # 出错时也把响应体解析出来：调用方需要区分「标签名已被不可变 Release
        # 占用」这类可重试的错误与其他失败，只拿到状态码是分不出来的。
        raw = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw) if raw.strip() else None
        except json.JSONDecodeError:
            parsed = raw
        return e.code, parsed
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        # 网络层错误（代理 502、DNS、连接超时）此前会直接抛栈：调用方那层
        # 拿不到状态码，一次抖动就能让整批发布中断并留下孤儿标签。
        # 统一折算为「0 = 网络不可用」，由调用方按可重试处理。
        print(f"[告警] 网络请求失败：{e}")
        return 0, {"network_error": str(e)}
    except json.JSONDecodeError as e:
        # 拿到了响应但不是 JSON（代理返回的 HTML 错误页等）
        print(f"[告警] 响应不是合法 JSON：{e}")
        return 0, {"parse_error": str(e)}


def code_dir(project: str) -> Path:
    return PROJECTS_DIR / project / "code"


def test_dir(project: str) -> Path:
    """测试版目录 projects/<项目>/test/（与 code/ 并列，不归 version_guard 管）。"""
    return PROJECTS_DIR / project / "test"


def tag_base_test(project: str, version: str) -> str:
    """测试版标签基名：统一带 `test/<项目>/` 前缀。

    不用 devkit 的裸主干名特例——测试版是全新体系，标签需要一眼可辨且
    与正式标签完全不撞名（Immutable Releases 下撞了就无法重用）。
    """
    return f"test/{project}/{version}"


def local_projects() -> list[str]:
    """所有带 code/ 目录的项目（即真正有交付物的项目）。

    projects/ 本身不存在时返回空列表而不是抛异常：手动触发路径会先调用它
    拼提示信息，抛 FileNotFoundError 出去只会得到一个不带上下文的堆栈。
    """
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(p.name for p in PROJECTS_DIR.iterdir() if p.is_dir() and code_dir(p.name).is_dir())


# 归档目录不算主干：它们是已冻结的历史层，只供对照与回退，不参与发布。
#
# code/ 下不只有主干，还有 *_fix-archive/ 这类归档目录。若把它们也算作主干，
# 会出现两种错发：latest_trunk() 按 Φ 数字取最大时可能选中归档（例如
# A1_V_Φ9_fix-archive 的 Φ9 与真主干 A1_V_Φ9 并列），于是「只改了索引页」
# 的那次推送会给归档发一个 Release；改动归档文件本身时同理。
#
# 用后缀约定而不是版本号正则：意图更直接，也不必在发布脚本里重实现一遍
# 版本号语法（新增循环扩展层时不会牵连到这里）。
ARCHIVE_SUFFIX = "_fix-archive"


def is_trunk_dir(path: Path) -> bool:
    """目录是否是可发布的主干（归档目录不算）。"""
    return path.is_dir() and not path.name.endswith(ARCHIVE_SUFFIX)


def local_trunks(project: str) -> list[str]:
    d = code_dir(project)
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if is_trunk_dir(p))


def roman_value(token: str) -> int:
    """把罗马数字段转成数值；空串或非法串按 0 处理（视为「最老」）。"""
    total, prev = 0, 0
    for ch in reversed(token.upper()):
        val = ROMAN_VALUES.get(ch, 0)
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total


def trunk_sort_key(name: str) -> tuple[int, int, str]:
    """主干排序键：先比罗马数字，再比 Φ 数字，最后按名字兜底。

    只比 Φ 会选错主线：主线从 A1_V 递增到 A1_VI 后层号重置，
    A1_VI_Φ1 的 Φ 比 A1_V_Φ11 小，但它是更新的一代。
    """
    parts = name.split("_")
    roman = roman_value(parts[1]) if len(parts) > 1 else 0
    m = PHI_RE.search(name)
    phi = int(m.group(1)) if m else 0
    return (roman, phi, name)


def latest_trunk(project: str) -> str | None:
    """取最新的主干：先比罗马数字、再比 Φ 数字；都没有时退化为字典序最大的那个。"""
    trunks = local_trunks(project)
    if not trunks:
        return None
    return max(trunks, key=trunk_sort_key)


def tag_prefix(project: str) -> str:
    """DevKit 用裸主干名，其他项目加 `项目/` 前缀避免不同项目的 Φ 号相撞。"""
    return "" if project == DEVKIT else project + "/"


def tag_base(project: str, trunk: str) -> str:
    return tag_prefix(project) + trunk


def next_tag(project: str, trunk: str, existing: set[str]) -> str:
    """给定已存在的标签集合，算出该主干的下一个标签名。

    注意：`release_trunk()` 自引入双桶（code/test）后改为直接调
    `_bump_tag(base, existing)`，不再走本函数——两者行为等价（无冲突则
    用裸名，否则取未占用的 `.N`）。保留它是为了不破坏既有测试对标签
    命名规则的单独验证；若后续确认无外部调用，可连同其测试一并删除。
    """
    base = tag_base(project, trunk)
    if base not in existing:
        return base
    nums = [
        int(m.group(1))
        for name in existing
        if (m := re.fullmatch(re.escape(base) + r"\.(\d+)", name))
    ]
    return f"{base}.{(max(nums) + 1) if nums else 1}"


# compare / commits 两个接口的 `files` 字段都有**硬上限 300 且不支持分页**
# （实测：带 per_page / page 参数无效，响应里没有 rel="next"）。超过 300
# 个文件的单次比较会被静默截断，被截掉的主干就收不到 Release。
# 对策：compare 拿到本次的 commits 列表后，逐个 commit 取 files 再合并；
# 单个 commit 超过 300 文件仍会截断（GitHub 无解），此时明确告警而非假装成功。
FILES_HARD_LIMIT = 300


def _fetch_compare(repo: str, token: str, before: str, after: str) -> dict | None:
    status, data = api(
        "GET", f"{API}/repos/{repo}/compare/{before}...{after}", token
    )
    if status != 200 or not data:
        return None
    return data


def _files_of_commit(repo: str, token: str, sha: str) -> list[dict]:
    status, data = api("GET", f"{API}/repos/{repo}/commits/{sha}", token)
    if status != 200 or not data:
        print(f"[告警] 取提交 {sha[:7]} 的文件列表失败（HTTP {status}）。")
        return []
    files = data.get("files", [])
    if len(files) >= FILES_HARD_LIMIT:
        print(
            f"[告警] 提交 {sha[:7]} 的文件列表达到 {FILES_HARD_LIMIT} 上限，"
            "可能被截断；该提交涉及的主干若有遗漏，请手动补发。"
        )
    return files


def _files_of_commit(repo: str, token: str, sha: str) -> list[dict] | None:
    """取单个 commit 的 files；失败返回 None（区别于「成功但为空列表」）。"""
    status, data = api("GET", f"{API}/repos/{repo}/commits/{sha}", token)
    if status != 200 or not data:
        print(f"[告警] 取提交 {sha[:7]} 的文件列表失败（HTTP {status}）。")
        return None
    files = data.get("files", [])
    if len(files) >= FILES_HARD_LIMIT:
        print(
            f"[告警] 提交 {sha[:7]} 的文件列表达到 {FILES_HARD_LIMIT} 上限，"
            "可能被截断；该提交涉及的主干若有遗漏，请手动补发。"
        )
    return files


def changed_paths(repo: str, token: str, before: str, after: str) -> list[dict] | None:
    """返回本次推送的改动文件列表；无法可靠取得时返回 None。

    **优先使用 compare 的 files**：它是两次提交之间的「净 diff」，天然做了
    增删抵消——同一文件在中间提交里加过又删掉，净 diff 里就不会出现，
    不会误判「该主干有变化」而多发一个不可撤回的 Release。

    compare 的 files 有 300 硬上限且不分页，只有触顶时才退到「逐 commit
    取 files」：但 commit 级的简单并集**不做增删抵消**，可能把「加了又删」
    的文件误判为改动。因此 commit 路径会额外做一次抵消（见下），且任一
    commit 拉取失败都视为整次失败，避免静默漏发。
    """
    if not before or before == ZERO_SHA:
        return None
    compare = _fetch_compare(repo, token, before, after)
    if compare is None:
        return None

    net_files = compare.get("files", [])
    if len(net_files) < FILES_HARD_LIMIT:
        # 未触顶：净 diff 完整且语义正确，直接用。
        return net_files

    # 触顶：退到逐 commit，按最终状态抵消。compare 的 commits 列表上限 250，
    # 超过会静默缺块，因此先比对 total_commits。
    commits = compare.get("commits", [])
    total = compare.get("total_commits")
    if isinstance(total, int) and total > len(commits):
        print(
            f"[告警] compare 只返回了 {len(commits)}/{total} 个提交，"
            "逐 commit 取证不完整；为避免误发/漏发，本次不自动发布。"
        )
        return None

    # 用「每个文件最后一次出现时的状态」作为净效果。
    last: dict[str, dict] = {}
    for c in commits:
        sha = c.get("sha", "")
        if not sha:
            continue
        files = _files_of_commit(repo, token, sha)
        if files is None:
            print(f"[告警] 提交 {sha[:7]} 取证失败，本次不自动发布（避免漏发）。")
            return None
        for f in files:
            name = f.get("filename", "")
            if name:
                last[name] = f

    # 抵消：最后一次状态是 removed，说明最终树里没有这个文件——不算改动。
    return [f for f in last.values() if f.get("status") != "removed"]



def scan_changes(files: list[dict], bucket: str = "code") -> dict[str, dict]:
    """把改动文件按项目归拢，只保留真正需要发布的目录。

    `bucket` 决定认哪一种路径：
      · "code" → projects/<项目>/code/<主干>/<文件>（正式交付物）
      · "test" → projects/<项目>/test/<版本>/<文件>（测试版）
    两个桶互不可见：改 code/ 不会触发 test 发布，反之亦然。

    返回 {项目: {"trunks": [...]}}。索引页、目录页这类非交付物的改动
    不会让项目出现在结果里——它们不该产生 Release。
    """
    result: dict[str, dict] = {}
    for f in files:
        # 纯重命名默认跳过：整棵 code/ 搬进项目层的那次提交，每个文件都只是
        # 换了路径，若按路径首段判定会被认成所有主干都改了，一次发出多个
        # Release。但「同一主干内改了产物文件名」是真实改动（例如
        # deepseek_A1_V_Φ9_CN.html → deepseek_A1_V_Φ9_Fix_CN.html），
        # 这种情况不能漏发：比对前后路径的「项目/桶/主干」是否一致。
        if f.get("status") == "renamed":
            prev = f.get("previous_filename", "")
            if not prev:
                continue
            prev_parts = prev.split("/")
            cur_parts = f.get("filename", "").split("/")
            if prev_parts[:4] == cur_parts[:4]:
                pass          # 同一主干内改名：当作真实改动继续往下走
            else:
                continue      # 跨主干/跨目录搬迁：跳过
        parts = f.get("filename", "").split("/")
        # 路径形态：projects/<项目>/<bucket>/[<目录>/]<文件>
        if len(parts) < 4 or parts[0] != "projects" or parts[2] != bucket:
            continue
        project = parts[1]
        if len(parts) >= 5:
            trunk = parts[3]
            # 主干目录下的 index.html（含子目录里的）都只是目录页——卡片、
            # 徽标、日期，不是交付产物。把它算成「动了这个主干」，会让一次
            # 纯索引页改动（例如统一改页面头部的日期字段）给全部历史主干
            # 各发一个 Release。2026-11-21 实测踩到：一次 51 个索引页的
            # 文案改动连发了 20 多个 Release，且因 Immutable Releases 白烧掉
            # 一批标签名。按文件名判断而非固定层级，避免主干下出现子目录后
            # 同类问题复发。
            if parts[-1] == "index.html":
                continue
            entry = result.setdefault(project, {"trunks": []})
            if trunk not in entry["trunks"]:
                entry["trunks"].append(trunk)
    return result


def existing_tags(repo: str, token: str, project: str, trunk: str) -> set[str]:
    return existing_tags_by_base(repo, token, tag_base(project, trunk))


def existing_tags_by_base(repo: str, token: str, base: str) -> set[str]:
    """按标签基名查已存在的标签（含 `.N` 后缀变体）。"""
    url = f"{API}/repos/{repo}/git/matching-refs/tags/{urllib.parse.quote(base)}"
    status, data = api("GET", url, token)
    if status != 200 or not data:
        return set()
    names = set()
    for ref in data:
        name = ref.get("ref", "").removeprefix("refs/tags/")
        if name == base or name.startswith(base + "."):
            names.add(name)
    return names


def create_tag(repo: str, token: str, tag: str, sha: str) -> bool:
    status, _ = api(
        "POST", f"{API}/repos/{repo}/git/refs", token, {"ref": f"refs/tags/{tag}", "sha": sha}
    )
    return status in (201, 200)


def asset_name(filename: str) -> str:
    """把附件名转成 ASCII 安全形式。

    GitHub 会把 Release 附件名里的非 ASCII 字符换成别的字符：实测 Φ 变成了
    `.`，于是 deepseek_A1_V_Φ8_Fix_CN.html 上传后下载名成了
    deepseek_A1_V_.8_Fix_CN.html。上传时用 Phi 代替 Φ，另用 label 参数保留
    原写法供界面显示（label 若同样被净化也无副作用）。
    """
    return filename.replace("Φ", "Phi")


def upload_asset(repo: str, token: str, release_id: int, path: Path) -> bool:
    url = (
        f"{UPLOAD_API}/repos/{repo}/releases/{release_id}/assets"
        f"?name={urllib.parse.quote(asset_name(path.name))}"
        f"&label={urllib.parse.quote(path.name)}"
    )
    body = path.read_bytes()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Content-Type", "application/octet-stream")
    req.add_header("User-Agent", "devkit-auto-release")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return resp.status in (200, 201)
    except urllib.error.HTTPError as e:
        print(f"[告警] 上传 {path.name} 失败：HTTP {e.code}")
        return False
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        # 网络层异常此前会直接抛出：调用方在 create_tag 之后崩溃，留下草稿
        # 与孤儿标签。这里折算成 False，让上层走正常的「附件不足 → 回滚」。
        print(f"[告警] 上传 {path.name} 网络错误：{e}")
        return False


def _has_release_for_tag(repo: str, token: str, tag: str) -> bool | None:
    """该标签名下是否已经有 Release 存在（用于避免误删别人的标签）。

    返回 True / False / None：
      · True  —— 确认存在
      · False —— 确认不存在（404）
      · None  —— 查询失败（网络错误、5xx、限流）。**调用方必须当作「可能
                 存在」处理**：此前把任何非 200 都当成 False，一次 5xx 就会
                 走到删标签分支，可能删掉别人的 Release 标签。
    """
    status, _ = api(
        "GET", f"{API}/repos/{repo}/releases/tags/{urllib.parse.quote(tag)}", token
    )
    if status == 200:
        return True
    if status == 404:
        return False
    print(f"[告警] 查询标签 {tag} 的 Release 失败（HTTP {status}），按「可能存在」处理，不删标签。")
    return None


def _is_burned_payload(data) -> bool:
    """响应体是否在说「这个标签名已被不可变 Release 占用」。"""
    text = json.dumps(data, ensure_ascii=False) if data is not None else ""
    return "immutable" in text and "tag_name" in text


def publish_release(repo: str, token: str, release_id: int) -> tuple[bool, bool]:
    """把草稿改为正式发布。

    草稿阶段附件可以随便加；一旦 draft=False 且仓库开了 Immutable Releases，
    附件就锁死了。所以发布必须是最后一步，且只在附件全部就位后执行。

    返回 (是否成功, 是否因「标签名被不可变 Release 占用」而失败)。后一种失败
    是可恢复的：换一个带后缀的标签名重来即可，调用方据此自动递增后缀。
    """
    status, data = api(
        "PATCH", f"{API}/repos/{repo}/releases/{release_id}", token, {"draft": False}
    )
    if status in (200, 201):
        return True, False
    return False, _is_burned_payload(data)


def delete_release_and_tag(repo: str, token: str, release_id: int, tag: str) -> None:
    """回滚：删掉空壳 Release 与它占用的标签，避免下次被判定为「标签已存在」。"""
    status, _ = api("DELETE", f"{API}/repos/{repo}/releases/{release_id}", token)
    if status not in (204, 200, 404):
        print(f"[告警] 回滚时删除 Release {release_id} 失败（HTTP {status}），请手动清理。")
    # 标签可能已经挂在 Release 上被一起删掉，404 视为已清理
    status, _ = api(
        "DELETE", f"{API}/repos/{repo}/git/refs/tags/{urllib.parse.quote(tag)}", token
    )
    if status not in (204, 200, 404, 422):
        print(f"[告警] 回滚时删除标签 {tag} 失败（HTTP {status}），请手动清理。")


def release_trunk(
    repo: str,
    token: str,
    project: str,
    trunk: str,
    sha: str,
    mode: str,
    forced_tag: str | None = None,
) -> bool:
    is_test = mode == "test"
    trunk_dir = (test_dir(project) if is_test else code_dir(project)) / trunk

    if not is_test:
        # 兜底：即便调用方没过滤，归档目录也不得发布
        if not is_trunk_dir(trunk_dir):
            print(f"[告警] {project}/{trunk} 不是可发布的主干（归档或不存在），跳过。")
            return False

    if not trunk_dir.is_dir():
        print(f"[告警] {project}/{trunk} 目录不存在，跳过。")
        return False

    files = sorted(trunk_dir.glob("deepseek_*.html"))
    if not files:
        print(f"[告警] {project}/{trunk} 下没有版本文件，跳过。")
        return True

    base = tag_base_test(project, trunk) if is_test else tag_base(project, trunk)
    existing = existing_tags_by_base(repo, token, base)
    if forced_tag:
        if forced_tag in existing:
            print(f"[问题] 标签 {forced_tag} 已存在。换一个后缀，或删掉旧标签后重试。")
            return False
        tag = forced_tag
    else:
        tag = base if base not in existing else _bump_tag(base, existing)
    # attempted 记录已试过的名字，被不可变 Release 烧掉后换下一个后缀
    attempted: set[str] = set()

    while True:
        attempted.add(tag)
        label = "测试版" if is_test else "主干"
        print(f"—— {project} · {label} {trunk} → 标签 {tag}（{len(files)} 个附件）")

        ok, burned = _release_one(repo, token, project, trunk, tag, sha, mode, files)
        if ok:
            return True
        if not burned:
            return False

        # 名字被烧掉：删干净草稿与标签，换一个后缀重来
        print(
            f"[告警] 标签名 {tag} 已被一个不可变 Release 永久占用（删掉 Release 也解不开），"
            "改用下一个后缀重试。"
        )
        if forced_tag:
            # 手动指定了名字，不擅自换名，报错让人决定
            print(
                f"[问题] 手动指定的标签 {forced_tag} 无法使用。"
                f"请换一个后缀，例如 {_bump_tag(base, existing | attempted)}。"
            )
            return False
        tag = _bump_tag(base, existing | attempted)


def _bump_tag(base: str, taken: set[str]) -> str:
    """在 base 之后取一个未被占用的 `.N` 后缀。"""
    n = 1
    while f"{base}.{n}" in taken:
        n += 1
    return f"{base}.{n}"


def _release_one(
    repo: str,
    token: str,
    project: str,
    trunk: str,
    tag: str,
    sha: str,
    mode: str,
    files: list[Path],
) -> tuple[bool, bool]:
    """为一个确定的标签名执行「建标签 → 建草稿 → 传附件 → 发布」。

    返回 (是否成功, 是否因标签名被不可变 Release 占用而失败)。
    """
    if not create_tag(repo, token, tag, sha):
        print(f"[问题] 创建标签 {tag} 失败。")
        return False, False

    is_test = mode == "test"
    # 测试版必须一眼可辨：标题加【test】前缀、标记为 prerelease。
    # 标签名本身也带 `test/` 前缀（见 tag_base_test）。
    release_name = f"【test】{tag}" if is_test else tag

    status, release = api(
        "POST",
        f"{API}/repos/{repo}/releases",
        token,
        {
            "tag_name": tag,
            "name": release_name,
            "body": build_notes(project, trunk, mode),
            # 必须先建草稿：仓库开了 Immutable Releases，正式发布后附件就传不进去了
            "draft": True,
            "prerelease": is_test,
        },
    )
    if status not in (201, 200) or not release:
        burned = _is_burned_payload(release)
        # 只有确认这个名字是我们刚建的、且没有别的 Release 挂在上面时，才删标签。
        # 否则「该名字已有 Release」的 422 会把别人的标签删掉。
        if _has_release_for_tag(repo, token, tag) is False:
            api("DELETE", f"{API}/repos/{repo}/git/refs/tags/{urllib.parse.quote(tag)}", token)
        if burned:
            # 建草稿这一步就被判「名字不可用」，与发布时被拒是同一回事
            return False, True
        print(f"[问题] 创建 Release 草稿 {tag} 失败（HTTP {status}）。")
        return False, False

    release_id = release["id"]
    uploaded = 0
    for path in files:
        if upload_asset(repo, token, release_id, path):
            uploaded += 1

    if uploaded != len(files):
        print(f"[问题] {tag} 有附件未上传成功（{uploaded}/{len(files)}），已回滚草稿与标签。")
        delete_release_and_tag(repo, token, release_id, tag)
        return False, False

    published, burned = publish_release(repo, token, release_id)
    if not published:
        if burned:
            # 名字被烧掉是可恢复的，由调用方换后缀重试；先清干净
            delete_release_and_tag(repo, token, release_id, tag)
            return False, True
        print(f"[问题] {tag} 附件已传齐，但发布（draft=false）失败，已回滚草稿与标签。")
        delete_release_and_tag(repo, token, release_id, tag)
        return False, False

    print(f"   已发布 {tag}，附件 {uploaded}/{len(files)}")
    return True, False


# dispatch 的 trunk 来自 workflow_dispatch 的手工输入，会直接被拼进文件路径。
# 只允许单段目录名：挡住 `..`、`../x`、以及任何分隔符，避免读到 projects 之外。
SAFE_TRUNK_RE = re.compile(r"[^/\\]+")


def is_safe_trunk_name(trunk: str) -> bool:
    return bool(trunk) and trunk not in (".", "..") and bool(SAFE_TRUNK_RE.fullmatch(trunk))


def plan_dispatch(
    project: str, trunk: str, suffix: str, kind: str = "code"
) -> tuple[list[tuple[str, str, str]], str | None, str]:
    """手动触发：为指定项目的指定主干（或测试版本）补发一个 Release。

    `kind="test"` 时目标是 `projects/<项目>/test/<版本>/`，标签走
    `test/<项目>/<版本>`，Release 标记为 prerelease。
    """
    if not is_safe_trunk_name(trunk):
        return [], None, f"[问题] 主干名不合法：{trunk!r}（不得包含路径分隔符或为 . / ..）"

    if kind == "test":
        target_dir = test_dir(project) / trunk
        if not target_dir.is_dir():
            msg = f"[问题] 找不到测试版 projects/{project}/test/{trunk}。"
            if test_dir(project).is_dir():
                vers = sorted(p.name for p in test_dir(project).iterdir() if p.is_dir())
                if vers:
                    msg += "现有测试版：" + "、".join(vers)
            return [], None, msg
        base = tag_base_test(project, trunk)
        forced = f"{base}.{suffix}" if suffix else None
        reason = f"手动触发，补发 {project} 的测试版 {trunk}（prerelease）"
        if suffix:
            reason += f"（指定标签后缀 {suffix}）"
        return [(project, trunk, "test")], forced, reason

    # 与自动路径用同一判定：归档目录（*_fix-archive）不是可发布主干。
    if not is_trunk_dir(code_dir(project) / trunk):
        msg = f"[问题] 找不到可发布的主干 projects/{project}/code/{trunk}。"
        if (code_dir(project) / trunk).is_dir():
            msg += "（该目录是归档，不能发布）"
        trunks = local_trunks(project)
        if trunks:
            msg += "现有主干：" + "、".join(trunks)
        return [], None, msg
    forced = f"{tag_base(project, trunk)}.{suffix}" if suffix else None
    reason = f"手动触发，补发 {project} 的主干 {trunk}"
    if suffix:
        reason += f"（指定标签后缀 {suffix}）"
    return [(project, trunk, "manual")], forced, reason


def plan_auto(
    files: list[dict] | None,
    files_test: list[dict] | None = None,
) -> tuple[list[tuple[str, str, str]], str]:
    """自动触发：按改动文件决定发布哪些 (项目, 主干, 模式)。

    目标是三元组而不是「目标 + 模式字典」：两者分开维护时，任何一条新增
    分支只要漏写一处就会失步，最后在 main() 里 KeyError。
    """
    if files is None and files_test is None:
        # 无法比较提交范围（force-push、compare 404 等）。此前的做法是「退化为
        # 给全部项目的全部主干各发一个 Release」——一次异常能连发十几个，
        # 且每个都新建标签，清理起来很麻烦。宁可这次不发，日志写清楚原因，
        # 需要时用 workflow_dispatch 手动补发。
        return [], "无法比较提交范围（可能是 force-push 或 compare 接口异常），为安全起见本次不自动发版；如需发布请手动触发并指定主干"

    # 某一桶传 None 表示「本次不关心该桶」（调用方按需只传一边），
    # 不是「比较失败」——后者已在上面拦掉。
    changes = scan_changes(files or [])
    targets: list[tuple[str, str, str]] = []
    reasons: list[str] = []

    for project in sorted(changes):
        if not code_dir(project).is_dir():
            continue
        entry = changes[project]
        # 与 local_trunks 用同一判定：改了归档目录不算「动了主干」，
        # 否则会给归档发一个 changed 模式的 Release。
        real = [t for t in entry["trunks"] if is_trunk_dir(code_dir(project) / t)]
        if real:
            targets.extend((project, t, "changed") for t in real)
            reasons.append(f"{project}：" + "、".join(real))
        # 只改了索引页 / 目录页 / README 这类非交付物时，不再给最新主干发
        # 「无功能更新」Release：索引页不是产物，改它不该产生新版本。
        # 2026-11-21 之前这里走 latest_trunk()，结果一次纯文案改动给每个项目
        # 都烧掉一个标签名（Immutable Releases 下不可重用）。

    # 测试版桶：与正式版同样靠「改了哪个目录」判断，与分支无关。
    # main() 自动路径会把同一份改动清单同时传给两个桶，因此一次推送若
    # 同时改了 code/ 与 test/，会分别产出正式版与测试版两个 Release。
    if files_test is not None:
        test_changes = scan_changes(files_test, bucket="test")
        for project in sorted(test_changes):
            base = test_dir(project)
            if not base.is_dir():
                continue
            entry = test_changes[project]
            real = [v for v in entry["trunks"] if (base / v).is_dir()]
            if real:
                targets.extend((project, v, "test") for v in real)
                reasons.append(f"{project}（测试版）：" + "、".join(real))

    if not targets:
        return [], "本次推送未改动任何项目的交付物，不发布任何 Release"

    return targets, "；".join(reasons)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    before = os.environ.get("BEFORE_SHA", "").strip()
    after = os.environ.get("AFTER_SHA", "").strip()
    dispatch_project = os.environ.get("DISPATCH_PROJECT", "").strip() or DEVKIT
    dispatch_trunk = os.environ.get("DISPATCH_TRUNK", "").strip()
    dispatch_suffix = os.environ.get("DISPATCH_SUFFIX", "").strip()
    dispatch_kind = os.environ.get("DISPATCH_KIND", "").strip() or "code"

    if not repo or not token or not after:
        print("[问题] 需要 GITHUB_REPOSITORY、GITHUB_TOKEN、AFTER_SHA 环境变量。")
        return 1

    forced_tag: str | None = None

    targets: list[tuple[str, str, str]]

    if dispatch_trunk:
        if dispatch_project not in local_projects():
            print(
                f"[问题] 找不到项目 projects/{dispatch_project}/code/。现有项目："
                + ("、".join(local_projects()) or "（无）")
            )
            return 1
        targets, forced_tag, reason = plan_dispatch(
            dispatch_project, dispatch_trunk, dispatch_suffix, dispatch_kind
        )
        if not targets:
            print(reason)
            return 1
    else:
        files = changed_paths(repo, token, before, after)
        # before 非空却拿不到改动列表，说明「本该能比较但失败了」（compare
        # 5xx、限流、网络中断）。此时若照旧返回 0，会显示「无需发布」的绿色，
        # 让人误以为本次没有改动。明确报错退出，提醒排查后手动补发。
        if files is None and before and before != ZERO_SHA:
            print("[问题] 无法获取本次推送的改动文件（compare 接口失败或网络异常），为安全起见本次不发布。")
            print("       请检查网络/限流后，用 workflow_dispatch 手动补发受影响的主干。")
            return 1
        # 两个桶都由「改了哪些目录」决定，与推送来自哪个分支无关：
        #   · projects/<项目>/code/   → 正式版
        #   · projects/<项目>/test/   → 测试版
        # 同一次推送可以同时产出两种目标。
        targets, reason = plan_auto(files, files)

    print(f"仓库 {repo} · {reason}")
    print("将发布：" + ("、".join(f"{p}/{t}" for p, t, _ in targets) if targets else "（无）"))
    print()

    if not targets:
        print("发布完成（无需发布）。")
        return 0

    ok = True
    for project, trunk, mode in targets:
        # 目标目录按桶取：测试版在 test/ 下，写死 code/ 会让测试版目标
        # 一律被当成「不存在」而静默跳过（PR #100 引入双桶时漏改）。
        bucket = "test" if mode == "test" else "code"
        target_dir = (test_dir(project) if mode == "test" else code_dir(project)) / trunk
        if not target_dir.is_dir():
            print(f"[告警] projects/{project}/{bucket}/{trunk} 不存在，跳过。")
            continue
        try:
            if not release_trunk(repo, token, project, trunk, after, mode, forced_tag):
                ok = False
        except Exception as e:  # noqa: BLE001 —— 一个目标出错不能拖垮其余目标
            # 此前这里没有 try：任意一个目标抛异常（例如网络在 create_tag
            # 之后断开），整批发布立即中止，后面的目标一个都不会发。
            print(f"[问题] {project}/{trunk} 发布时抛出异常：{type(e).__name__}: {e}")
            ok = False

    print()
    print("发布完成。" if ok else "发布结束，但存在失败项。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
