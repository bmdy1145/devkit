# 维护日志

> 本文件记录仓库的**当前状态、审计结论与待办事项**，供后续会话接手时快速建立上下文。
> 与 `CLAUDE.md` 的分工：`CLAUDE.md` 是**规则**（怎么做事），本文件是**状态**（现在是什么情况、还欠什么）。
>
> **每次改动都必须同步更新本文件**：改动本身、由此产生的新问题、已解决问题的状态。
> 具体约定见下方「维护约定」。

- 最近更新：2026-11-29
- 记录时所在分支：`docs/maintenance-log`，基于 `main@d0a66d5`
- PR #101（测试版体系扩到五个项目 + 自检加固）已于 2026-11-29 合并为 `d0a66d5`
- 本文件随 `docs/maintenance-log` 分支提交，是新加入 `main` 的文件
- 同步改动：`CLAUDE.md` 的「仓库形态」新增「开工前先读本文件」的指引（内外两份已同步）

---

## 一、仓库全貌

### 规模

| 项 | 数量 |
|---|---|
| 仓库文件（不含 `implementations/`） | 247 |
| HTML | 187（其中版本文件 120、导航页 66） |
| Python（`.github/scripts/`） | 18 |
| Workflow | 9 |
| Markdown | 12 |
| 多语言实现（`implementations/`） | 135 文件，6 语言 × core/full × 4 项目 |

### 结构

```
/
├── index.html            项目选择台（5 个项目 + 底部「测试版本」入口）
├── 404.html              旧路径兜底（/devkit/code/** → /devkit/projects/devkit/code/**）
├── projects/
│   ├── index.html
│   └── <项目>/
│       ├── index.html            项目落地页
│       ├── code/index.html       分支索引
│       ├── code/<主干>/          正式版（deepseek_*.html + index.html）
│       └── test/<版本>/          测试版（生成物，带内置自检）
├── test/                 测试版入口（index.html + 每项目一页）
├── docs/                 branching / github-settings / multi-language
├── implementations/      多语言实现（只做安全修复，不跟进功能）
└── .github/              workflows + scripts
```

### 当前各项目主线

| 项目 | 主线 | 最新交付物 | 说明 |
|---|---|---|---|
| devkit | `A1_VI_Φ1` | `deepseek_A1_VI_Φ1_CN.html` | 重构前基线，单套默认皮肤；Φ10/Φ11 重构线已冻结 |
| writer | `A1_I_Φ6` | `deepseek_A1_I_Φ6_CN.html` | 8 款皮肤并行 |
| persona | `A1_II_Φ15` | `deepseek_A1_II_Φ15_CN.html` | 8 款皮肤并行 |
| dircleaner | `A1_II_Φ9` | `deepseek_html_20261115_phi9.html` | 8 套多主题；**文件名不含版本号** |
| submerge-pro | `A1_II_Φ11` | `deepseek_A1_II_Φ11_CN.html` | 9 主题 + 1 九合一 |

### 测试版

`projects/<项目>/test/<基线版本>_Test<N>/`，由 `build_test_version.py` 从正式版逐字节复制 + 注入自检生成，**不要手改**。

| 项目 | 测试版 | 自检项 |
|---|---|---|
| devkit | `A1_VI_Φ1_Test1` | 17 |
| writer | `A1_I_Φ6_Test1` | 15 |
| persona | `A1_II_Φ15_Test1` | 15 |
| dircleaner | `A1_II_Φ9_Test1` | 15 |
| submerge-pro | `A1_II_Φ11_Test1` | 14 |

---

## 二、守卫与检查（本地怎么跑）

```bash
export CHROME_BIN='C:/Program Files/Google/Chrome/Application/chrome.exe'
python .github/scripts/link_check.py            # 相对链接
python .github/scripts/size_guard.py            # 单文件体积（380 警告 / 520 失败）
python .github/scripts/version_guard.py         # 版本号结构 + 四处一致 + node --check
python .github/scripts/smoke_test.py            # 无头 Chrome 打开全部页面（约 530 秒）
python .github/scripts/test_guard.py            # 测试版结构 + HTML 骨架 + 清单对齐
python .github/scripts/build_test_version.py --check   # 测试版漂移
python .github/scripts/test_selftest_runner.py  # 实跑五个测试版自检（约 16 秒）
python -m unittest discover -s .github/scripts -p 'test_*.py'   # 89 用例
```

### 当前基线（2026-11-29 全绿）

| 检查 | 结果 |
|---|---|
| `link_check` | 197 文件 / 616 链接 / 0 失效 |
| `size_guard` | 120 文件 / 0 问题（最大 352 KB，余量 28 KB） |
| `version_guard` | 0 问题 / 0 告警 / 37 信息（全是皮肤快照惯例） |
| `smoke_test` | 186 文件 / 0 问题（**单次约 530 秒，CI 最大耗时项**） |
| `test_guard` | 5 个测试版 / 0 问题 |
| `build_test_version --check` | 无漂移 |
| `test_selftest_runner` | 5/5 通过（17+15+15+15+14） |
| `unittest` | 89 全过 |

### CI 现状

`.github/workflows/repo-checks.yml` 共 8 个 job；`version-guard.yml` 1 个；另有 `release-on-main.yml`、`build-implementations.yml`、`pr-labeler.yml`、`cleanup-merged-branches.yml`。

**这些检查只报告、不拦截**：`docs/github-settings.md` 记录「必需状态检查」为**暂不启用**。绿色不等于 PR 会被自动阻止合并。

---

## 三、本次全仓库审计结论（2026-11-29）

审计方式：8 项守卫全跑 + 两个独立审查代理 + 针对性实测。**未改动任何产品文件**，只做只读核查。

### 严重（建议优先处理）

| # | 问题 | 位置 | 影响 |
|---|---|---|---|
| A1 | **`devkit_logic_test.py` 恒跳过，CI 假绿** | `devkit_logic_test.py:502-511,607-611` | 当前主线无 `__devkitTest` 缝，脚本打印「跳过」并 `return 0`；CI 的「DevKit 行为单测」job 永远 success 但什么都没测。已实测确认 `rc=0` |
| A2 | **`build-implementations.yml` 违反 Immutable Releases 顺序** | `build-implementations.yml:447` | 用 `gh release create ... artifacts/*.exe` 一步发布。`auto_release.py:24-28` 明确记录过同一顺序导致「附件 0/N + HTTP 422」的事故（2026-11-06 persona 两个空 Release）。应改为 建草稿 → 传附件 → 转正式 |
| A3 | **`workflow_dispatch` 未校验分支** | `release-on-main.yml:23-28,65-77` | 可在任意 feature 分支手动触发，用未合并代码打标签发版 |
| A4 | **Φ8 归档页链接全部指向上一级** | `projects/devkit/code/A1_V_Φ8_fix-archive/index.html:230-353` | 9 个归档卡片 `href` 都写 `../A1_V_Φ8/...Fix_Fix_CN.html`，归档文件本身 **0 入链**，目录页点进去看到的是后继版本。Φ9/Φ10 归档页均正常，仅 Φ8 有此问题 |
| A5 | **`api()` 异常处理不完整** | `auto_release.py:76-88`，主循环 `:662-671` 无 try | 只捕 `HTTPError`；`URLError`/超时/非 JSON 直接抛栈，`create_tag` 后崩溃会留下草稿与孤儿标签，后续目标全部丢弃 |
| A6 | **`_has_release_for_tag` 非 200 即视为「无 Release」** | `auto_release.py:311-316`，配合 `:468-469` 删标签 | 5xx 时会误判，可能删掉真实 Release 的标签 |

### 中等

| # | 问题 | 位置 | 影响 |
|---|---|---|---|
| B1 | 5 个项目落地页都没有测试版入口 | `projects/*/index.html` | 只能从根页底部或直接输入 `/test/` 进入；与 `docs/branching.md`「三处补卡片」的意图不符 |
| B2 | `projects/devkit/code/index.html` 漏列两个归档目录 | `projects/devkit/code/index.html:159-240` | Φ8、Φ10 归档无法从分支索引进入（仅 Φ9 有卡片） |
| B3 | `version_guard` 把 `*_fix-archive` 当主干校验 | `version_guard.py:224` | 与「归档冻结、发布脚本排除归档」的约定冲突，归档不合规会误红 |
| B4 | `test_guard` 的 `VERSION_RE` 拒绝循环扩展层 | `test_guard.py:45-47` | `version_guard.py:42` 允许 `ΨΩΣΛΠΔ`，`test_guard` 只认 `[A-Za-z]`；已实测 `A1_V_Φ9_Ψ1_Test1` 被拒 |
| B5 | 并发队列只保留一个 pending | `release-on-main.yml:56-58`、`build-implementations.yml:39-41` | 连续 3 次推送会静默取消中间一次，被丢那次的改动可能永无 Release |
| B6 | `build-implementations` 在 PR 事件上也授予 `contents: write` | `build-implementations.yml:35-36` | 同仓 PR 可改工作流提权；应拆 job 权限或在 step 级收窄 |
| B7 | `compare` 最多返回 300 文件 | `auto_release.py:210` | 超大提交会漏发；`renamed` 一律跳过（`:231`），纯改文件名不触发发布 |
| B8 | 行为测试的默认目标写死版本号 | `devkit_logic_test.py:52`、`share_image_test.py:51`、`start_prompt_test.py:52`、`snapshot_other_test.py:73` | 主线升级后若不改脚本，这些测试会直接失败（devkit）或继续测旧版本（persona ×3）。**这是最可能在未来某次升级时突然变红的点** |

### 轻微

| # | 问题 | 位置 |
|---|---|---|
| C1 | `label_pr` 只取前 100 个改动文件；`cleanup_branches` 只取前 100 个分支/PR | `label_pr.py:118-120`、`cleanup_branches.py:78,84` |
| C2 | `version_guard` 的 `CURRENT_VERSION` 只认单引号且取首个匹配 | `version_guard.py:169-171` |
| C3 | `size_guard` 写死母本文件名与 9 个主题块 | `size_guard.py:99-102,112` |
| C4 | `make_release_notes` 的自检项数与自检脚本无交叉校验 | `make_release_notes.py:125-131` |
| C5 | `link_check` 只匹配双引号 `href`、跳过 `/` 开头的站内绝对路径 | `link_check.py:30,45-47` |
| C6 | `repo-checks` 用单个 step 串跑三个单测，首个失败后两个不执行 | `repo-checks.yml:83-86` |
| C7 | `latest_trunk` / `next_tag` 已无调用（死代码） | `auto_release.py:170-203` |
| C8 | dircleaner 当前版本缺 CSP（4 个缺 CSP 文件里唯一非历史归档） | `projects/dircleaner/code/A1_II_Φ9/deepseek_html_20261115_phi9.html:63` |
| C9 | 测试版产品文件的「返回版本索引」`../` 与正式版语义不同（指到 `test/` 而非版本目录） | persona `…_Test1_CN.html:1282` |
| C10 | `smoke_test` 单次约 530 秒（186 文件 × 约 2.8 秒），是 CI 最大耗时项 | — |
| C11 | `404.html` 的兜底链接硬编码 `/devkit/projects/`，未用同一文件里的 `BASE` 常量拼接 | `404.html:82,99-100` |
| C12 | `projects/<项目>/test/index.html` 的面包屑「项目」一级指向镜像树 `../../../test/<项目>/`，与 `test/<项目>/index.html` 的 `../` 形成绕行；链接有效但层级语义不直观 | `projects/devkit/test/index.html:155`、`test/devkit/index.html:154` |

### 审计确认「无问题」的项

- 66 个规定层级的目录全部有 `index.html`，无缺失。
- 120 个版本文件：目录页断链 0，未链接 9（即 A4 的 Φ8 归档）。
- 根页、`projects/index.html`、`test/index.html` 均列齐五个项目/五个测试版。
- 面包屑全部可解析，0 断链。
- 两个 `pull_request_target` 工作流均未检出 PR 代码（安全要求满足）。
- `release-on-main` 的 `DISPATCH_*` / `BEFORE_SHA` 与脚本读取完全一致。
- `test_guard` 的清单 ↔ 磁盘双向对齐；`CHECKED_PROJECTS` 与实际相符。
- 五个测试版的自检项数与 `SELFTEST_COUNTS` 一一对应（17/15/15/15/14）。
- 五个项目落地页的「最新版本直达」均指向真实文件。
- 404.html 的 `BASE='/devkit'` 与仓库名一致。
- submerge Φ11 的 CSP 差异（1 个无字体域）与其是否加载 Google Fonts 完全对应，属正确行为。
- `implementations/` 的构建工作流按目录自动枚举，新增项目无需改工作流。
- `.pyc` 已被 `.gitignore` 正确忽略，0 个入库。

---

## 四、已知的「有意为之」行为（避免误判为缺陷）

| 项 | 说明 |
|---|---|
| 皮肤变体不互相列在结构块 | `version_guard` 输出的 37 条「结构块未列出同主干的这些版本」全部是皮肤快照惯例 |
| `version_guard` 只覆盖 devkit / writer / persona | dircleaner 与 submerge-pro 没有 `CURRENT_VERSION` 字段，硬套会全是误报 |
| 测试版目录名的 `_CN` 规则 | dircleaner 不带 `_CN`（其正式版文件名本就没有版本号），其余四个带 |
| `devkit_logic_test.py` 跳过时 rc=0 | **这是缺陷 A1**，但在修好之前，CI 上它就是绿的——不要以为它在测东西 |
| 根页的「测试版本」入口在页面最下方 | 按用户明确要求放置 |
| 测试版产品文件内的「当前最新版本」保留基线值 | 生成器有意不改：那一段记录的是正式版版本树 |

---

## 五、待办清单（按优先级）

### 高

- [ ] **A1** 决定 `devkit_logic_test.py` 的走向：为 `A1_VI_Φ1` 挂 `#selftest` 测试缝，或让「跳过」返回非 0 退出码 / 在 CI 里显式标记为 skipped
- [ ] **A2** `build-implementations.yml` 改为「建草稿 → 传附件 → 转正式」
- [ ] **A3** `release-on-main.yml` / `auto_release.py` 增加「手动触发必须来自 `main`」的校验
- [ ] **A4** 修 `A1_V_Φ8_fix-archive/index.html` 的 9 个 `href`

### 中

- [ ] **B1** 五个项目落地页加测试版入口
- [ ] **B2** `projects/devkit/code/index.html` 补 Φ8 / Φ10 归档卡片
- [ ] **B3** `version_guard` 遍历时跳过 `*_fix-archive`
- [ ] **B4** `test_guard` 的 `VERSION_RE` 支持 `ΨΩΣΛΠΔ` 循环层
- [ ] **B6** `build-implementations` 按 event 拆分权限
- [ ] **B8** 行为测试的默认目标改为「自动取最新主干」（`auto_release.latest_trunk` 已有现成逻辑可复用）

### 低

- [ ] C1–C12 按需处理（详见上表）

---

## 六、维护约定

**每次改动都必须更新本文件**，具体：

1. **改了规则或结构**（新增项目、改目录约定、改发布流程）→ 更新「一、仓库全貌」与「二、守卫与检查」。
2. **修掉了一个已知问题** → 在「三、本次审计结论」对应条目上标 ✅ 并注明修复方式与提交号；或在「五、待办清单」勾掉。
3. **发现了新问题** → 追加到「三」的对应严重度分组，并同步进「五」的待办。
4. **确认了「不是问题」** → 追加到「三、审计确认无问题的项」或「四、有意为之」，避免后续会话重复排查。
5. **每次审计后**更新文件顶部的「最近更新」日期与「记录时所在分支」。

不要在本文件里写「怎么做」（那是 `CLAUDE.md` 的职责），只写「现在是什么状态、还欠什么」。
