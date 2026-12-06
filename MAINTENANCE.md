# 维护日志

> 本文件记录仓库的**当前状态、审计结论与待办事项**，供后续会话接手时快速建立上下文。
> 与 `CLAUDE.md` 的分工：`CLAUDE.md` 是**规则**（怎么做事），本文件是**状态**（现在是什么情况、还欠什么）。
>
> **每次改动都必须同步更新本文件**：改动本身、由此产生的新问题、已解决问题的状态。
> 具体约定见下方「维护约定」。

- 最近更新：2026-12-06
- 记录时所在分支：`docs/mark-startup-failure-resolved`，基于 `main@3bc2b22`
- PR #101（测试版体系扩到五个项目 + 自检加固）已于 2026-11-29 合并为 `d0a66d5`
- PR #102（本文件 + 44 处审计修复）已于 2026-12-03 合并为 `6391979`
- PR #103（label_pr 漏标 + 补记）已于 2026-12-04 合并为 `f29b2af`
- PR #104（build gate 草稿误判 404 回归）已于 2026-12-05 合并为 `9716042`
- PR #105（build 用创建接口响应核验草稿）已于 2026-12-05 合并为 `4c1cf63`
- PR #106（devkit 测试版自检图标顶栏错位）已于 2026-12-05 合并为 `3bc2b22`
- PR #107（临时验证 pull_request_target，仅用于验证，已关闭未合并）
- 同步改动：`CLAUDE.md` 的「仓库形态」新增「开工前先读本文件」的指引（内外两份已同步）；单测文件清单补 `test_label_pr.py`

> **PR #102 的描述与内容不符（教训）**：该 PR 最初只含审计日志，正文写着「只新增日志、不改任何产品文件」；后续 44 处修复并入了同一分支，**正文和标签都没有同步更新**。合入后从 PR 页面看像是「只有 Docs」。
> 事实是合并提交 `6391979` 相对 `d0a66d5` 改了 33 个文件、+1293/−97（`git diff --stat d0a66d5 6391979` 可复核）。
> 教训：**PR 增补内容时必须同步改标题/正文/标签**；`label_pr.py` 也已补 `MAINTENANCE.md → area:docs` 规则（原先会误归 `area:other`）。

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
python .github/scripts/smoke_test.py            # 无头 Chrome 打开全部页面（4 路并发，约 90 秒）
python .github/scripts/test_guard.py            # 测试版结构 + HTML 骨架 + 清单对齐
python .github/scripts/build_test_version.py --check   # 测试版漂移
python .github/scripts/test_selftest_runner.py  # 实跑五个测试版自检（约 16 秒）
python -m unittest discover -s .github/scripts -p 'test_*.py'   # 123 用例
```

### 当前基线（2026-12-04 全绿）

| 检查 | 结果 |
|---|---|
| `link_check` | 198 文件 / 625 链接 / 0 失效 |
| `size_guard` | 120 文件 / 0 问题 |
| `version_guard` | 0 问题 / 0 告警 / 33 信息（全是皮肤快照惯例） |
| `smoke_test` | 186 文件 / 0 问题（4 路并发约 90 秒） |
| `test_guard` | 5 个测试版 / 0 问题 |
| `build_test_version --check` | 无漂移 |
| `test_selftest_runner` | 5/5 通过（17+15+15+15+14） |
| `unittest` | 123 全过 |

### CI 现状

`.github/workflows/repo-checks.yml` 共 8 个 job；`version-guard.yml` 1 个；另有 `release-on-main.yml`、`build-implementations.yml`、`pr-labeler.yml`、`cleanup-merged-branches.yml`。

**这些检查只报告、不拦截**：`docs/github-settings.md` 记录「必需状态检查」为**暂不启用**。绿色不等于 PR 会被自动阻止合并。

---

## 三、本次全仓库审计结论（2026-11-29）

审计方式：8 项守卫全跑 + 两个独立审查代理 + 针对性实测。**未改动任何产品文件**，只做只读核查。

### 审计发现（2026-11-29 首轮，**已全部在本地修复，尚未推送远端**）

> 修复说明：本轮按用户要求「暂时在本地工作，修复全部发现的问题」逐项处理。
> 每项的具体修法与反向对照结果见「五、待办清单」下方。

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
| C5 | `link_check` 只匹配双引号 `href` | `link_check.py:30,45-47` |
| C6 | `repo-checks` 用单个 step 串跑三个单测，首个失败后两个不执行 | `repo-checks.yml:83-86` |
| C7 | ~~`latest_trunk` / `next_tag` 已无调用（死代码）~~ **误判**：`test_release_planning.py` 仍用它们验证标签规则，保留 | `auto_release.py:170-203` |
| C8 | dircleaner 当前版本缺 CSP（4 个缺 CSP 文件里唯一非历史归档） | `projects/dircleaner/code/A1_II_Φ9/deepseek_html_20261115_phi9.html:63` |
| C9 | 测试版产品文件的「返回版本索引」`../` 与正式版语义不同（指到 `test/` 而非版本目录） | persona `…_Test1_CN.html:1282` |
| C10 | `smoke_test` 单次约 530 秒（串行 186 次 Chrome 冷启动） | — |
| C11 | `404.html` 的兜底链接硬编码 `/devkit/projects/`，未用同一文件里的 `BASE` 常量拼接 | `404.html:82,99-100` |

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
- 404.html 的 `BASE='/devkit'` 与仓库名一致（兜底链接已改为复用该常量，见 C11）。
- `projects/<项目>/test/index.html` 的面包屑 `../../../test/<项目>/` **不是绕行**：从该目录出发`../../../` 正好到仓库根，再进 `test/<项目>/` 即站点层测试页，是唯一正确路径。（审计代理曾误判为绕行，已复核更正。）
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

## 五、待办清单

**本轮已全部在本地修复，尚未推送远端**（用户明确要求「在我要求后再推送」）。

| 编号 | 问题 | 修复方式 | 验证 |
|---|---|---|---|
| A1 | CI 假绿 | `devkit_logic_test.py` 输出 `::notice::` 标记；CI 用独立 step + `$GITHUB_STEP_SUMMARY` 显式标注「已跳过，未执行断言」；`DEVKIT_TEST_STRICT=1` 可让跳过直接失败 | 严格模式实测 rc=1 |
| A2 | Immutable Releases 顺序 | `build-implementations.yml` 改为 建草稿 → 逐个上传 → `gh release edit --draft=false`；任一附件失败则删草稿与标签 | YAML 校验通过 |
| A3 | dispatch 未校验分支 | 新增「校验手动触发只允许 main」step；`checkout` 固定 `ref: main` | YAML 校验通过 |
| A4 | Φ8 归档 0 入链 | 9 个卡片 href 改回本目录同名 `_Fix_CN.html`，文案改「打开归档」 | 9 个文件全部被链接，0 死链 |
| A5 | API 异常不完整 | `api()` 补 `URLError`/超时/JSON 解析异常 → 状态 0；主循环按目标 try/except，一个失败不影响其余目标 | 新增 3 条用例 + 主循环异常实测 |
| A6 | 删标签误判 | `_has_release_for_tag` 改为三态 `True/False/None`，只有明确 404 才删标签 | 新增 4 条用例；旧实现反向对照红 2 条 |
| B1 | 项目落地页无测试入口 | 五个 `projects/*/index.html` 各加一个 `<section aria-labelledby="sec-test">` | 链接数 616 → 623，0 失效 |
| B2 | code 索引漏归档 | `projects/devkit/code/index.html` 补 Φ8 / Φ10 归档卡片 | 链接数 +2 |
| B3 | 归档被当主干校验 | `version_guard.py` 遍历时跳过 `*_fix-archive` | 信息数 37 → 33 |
| B4 | Ψ 循环层被拒 | `test_guard.VERSION_RE` 加入 `ΨΩΣΛΠΔ` | 5 种正反例全对 |
| B5 | 并发丢发布 | GitHub 只保留一个 pending 的机制无法在 workflow 内根治；在 `release-on-main.yml` 写明限制与手动补发命令 | 文档化兜底 |
| B6 | PR 事件写权限 | fork PR 若改动 `.github/workflows/` 直接拒绝；同仓 PR 不拦。**首版漏了 `pull-requests: read` 权限**（读不到文件列表会误伤所有 fork PR），已补并加「读不到则放行」兜底 | YAML 校验通过 |
| B7 | 300 文件上限 / renamed | **首版误用了无效的 page 分页**（实测 compare/commits 的 files 硬上限 300 且 `page` 参数无效、无 `rel="next"`）；改为：单提交直接用 compare.files，多提交逐个 commit 取 files 合并去重；触顶时明确告警。`renamed` 仅在同一「项目/桶/主干」内改名时算真实改动 | 实测 page=2 返回 0 文件；单/多提交/失败三路径用例通过 |
| B8 | 目标写死版本号 | 新增 `.github/scripts/latest_target.py`，四个行为测试共用它自动定位最新主干默认款 | 新增 7 条用例；四脚本实测定位正确 |
| C1 | 100 条分页上限 | `label_pr.py` / `cleanup_branches.py` 全部分页取全 | 语法校验通过 |
| C2 | 只认单引号 | `version_guard.py` 的正则接受单双引号 | 双引号实测通过 |
| C3 | `size_guard` 硬编码 | 自动定位 submerge 最新主线；母本按 glob 查找。**首版母本缺失时 `return` 会静默跳过全部校验**，已改为「功能脚本用多数票 + 其余校验照常」 | 移走母本 + 篡改主题块，仍报 3 个问题 |
| C4 | 项数无交叉校验 | 新增单测比对 `SELFTEST_COUNTS` 与脚本内 `check(` 数量 | 篡改项数反向对照变红 |
| C5 | 只匹配双引号 | `link_check` 正则同时匹配单双引号（含反向引用） | 单引号死链反向对照变红 |
| C6 | 单测串跑 | CI 拆成三个独立 step | YAML 校验通过 |
| C7 | 死代码误判 | 经复核 `test_release_planning.py` 仍在使用，保留 | — |
| C8 | dircleaner 缺 CSP | 补 CSP（放行 Google Fonts），测试版由生成器同步注入 | 生成器 --check 无漂移 |
| C9 | 测试版返回链接 | 生成器把 persona 的 `href="../"` 改写为 `href="./"`；正式版保持原样 | 测试版 `./` / 正式版 `../` 已核实 |
| C10 | smoke 530 秒 | 4 路有界并发，耗时 530s → 129s，结果一致 | 186 文件 0 问题 |
| C11 | 404 兜底链接硬编码 | 新增一段脚本用同一 `BASE` 常量给兜底链接赋值 | 链接检查通过 |
| C12 | 面包屑「绕行」 | **误判**，复核确认是唯一正确路径；已从问题清单移入「确认无问题」 | 逐层路径复核 |

### 全量检查追加发现（2026-12-02）

修复完成后做全量验证，又发现并修正了 3 个**修复本身引入或未做完**的问题：

| 编号 | 问题 | 修法 |
|---|---|---|
| B7 | 首版 `compare` 分页无效：实测 `page=2` 返回 0 文件，`per_page` 也不生效，files 硬上限 300 且无 `rel="next"` | 改为按 commit 遍历取 files 合并去重；单提交走 compare.files；触顶告警 |
| B6 | 首版 fork 守卫缺 `pull-requests: read`，`gh pr view --json files` 会失败并误伤所有 fork PR | 补权限 + 「读不到文件列表则放行」兜底 |
| C3 | 首版 `size_guard` 母本缺失时 `return` 直接跳过全部一致性校验（注释说降级、代码没实现） | 改为多数票兜底 + 其余校验照常执行 |

### 两轮代理审查追加修复（2026-12-02）

两个独立的只读审查代理最终返回，指出上一轮修复里仍存在的问题，逐条核实后已修：

| 严重 | 问题 | 修法 |
|---|---|---|
| 高 | `cleanup_branches.paged` 对 `/pulls?state=open` 又拼 `?per_page=` → `?state=open?per_page=`，参数失效，可能漏保护打开的 PR base | 按 path 是否含 `?` 选 `&`/`?` |
| 高 | `test_test_version_system.py` 的 `TestLatestTarget` 定义在 `if __name__=="__main__"` 之后 → 直跑时 7 条 latest_target 测试不执行（假绿） | `__main__` 块移到文件末尾 |
| 高 | `build-implementations` 的 `gh release create` 未查退出码，撞名时仍继续并可能 `delete --cleanup-tag` 误删既有 Release | create / edit 后都查 `$LASTEXITCODE`，create 失败即止 |
| 中 | `link_check` 新正则 `[^"']+` 在引号值含另一种引号时（如双引号 href 的值里含撇号）整条漏检 | 改为双/单引号各一条分支，各自只排除自身引号 |
| 中 | `smoke_test` 并发未传 `--user-data-dir`，共享默认 profile 的 SingletonLock 致偶发失败 | 每实例独立 `--user-data-dir`（耗时还从 129s 降到 85s） |
| 中 | `size_guard` 的 `PHI11_DIR` 仍写死 `A1_II_Φ11`，主线升代后静默指向旧目录 | 复用 `latest_target` 运行期定位 |
| 中 | `release-on-main` push 下强制 `ref: main`，与 AFTER_SHA 可能错位 | push 检出 `github.sha`，仅 dispatch 检出 main |
| 中 | `changed_paths` 失败返回 None → `plan_auto` 空结果 → main 返回 0（网络失败显示「无需发布」绿色） | before 非空且取不到改动时返回 1 |
| 中 | `upload_asset` 只捕 HTTPError，网络异常会抛栈留下草稿/孤儿标签 | 补 `URLError`/`OSError`/`TimeoutError` → 返回 False 走回滚 |
| 低 | `test_guard.VERSION_RE` 允许光秃秃的 `Ψ`（规范是 `Ψ1`） | 循环符号段强制跟数字 |
| 低 | `version_guard` 的 `grab` 取首个 `CURRENT_VERSION` 匹配，注释里的示例可能被误取 | 保持现状（现文件均单处赋值，无触发），记为已知限制 |

核实为**非问题**（未改）：`version_guard` 归档后缀与 `auto_release` 一致；`latest_target` 排序/默认款/跨项目解析正确；`label_pr` 与 `branches` 分页正确；`smoke` 的 `list.append` 在 GIL 下安全；`except Exception` 不吞 KeyboardInterrupt/SystemExit。

### 第二轮全量检测（2026-12-02，15 层）

修复完成后又做了一次穷举检测，**发现并修复 2 个新缺陷**：

| 缺陷 | 证据 | 修法 |
|---|---|---|
| 2 个导航页缺 `</html>`：`projects/submerge-pro/index.html`、`projects/submerge-pro/code/A1_II_Φ10/index.html` 以 `</body>` 结尾 | 逐页骨架扫描 | 补闭合标签；并把 `test_guard` 的骨架检查从「只查 test/」扩展到「全部 index.html」，加单测 `TestNavPagesSkeleton` |
| 生成器对换行敏感：正式版被存成 CRLF 时，`版本代号：…LF` 锚点失配，报出误导性的「锚点未唯一命中 0 次」 | 把正式版临时转 CRLF 后 `--check` 复现 | `build_test_version.py` 读入时归一 CRLF→LF；加单测 `TestGeneratorNewlineTolerance`（CRLF 与 LF 基线须产出一致结果），反向对照验证有效 |

其余 13 层全部通过：

| 层 | 检查 | 结果 |
|---|---|---|
| 1 | unittest discover + 三个 test_*.py 直跑 + link/size/version/test_guard/drift + YAML + Python 语法 | 106 用例全过；7 个 workflow 合法 |
| 2 | 并发 smoke（100s）+ 5 个自检 + 3 个 persona 行为测试 + devkit 显式跳过 | 全绿 |
| 3 | 发布链路分支穷举：api 异常折算、_has_release_for_tag 三态、changed_paths 三路径、主循环容错、renamed 三态 | 全对 |
| 4 | 全部 index.html 骨架、目录页死链、测试版入口、dircleaner CSP | 修后 0 问题 |
| 5 | 5 组测试版 vs 正式版字节差异（剔除注入块） | 仅预期改写 |
| 6 | 10 种发布说明生成、全项目 dispatch 规划、标签命名、归档拒发 | 全对 |
| 7 | 编码边界：Φ/空格/中文文件名、scan_changes 边界 | 全对 |
| 8 | 7 个 workflow 触发/权限静态核对 | 全对 |
| 9 | 漂移检测反向对照（改正式版不重生成须报红） | 有效 |
| 10 | 端到端：落地页→测试入口→自检按钮→标题 | 可用 |
| 11 | 5 个主线 CSP + object-src none + 自检脚本无 eval/Function/fetch | 全对 |
| 12 | 5 个主线无头加载控制台错误 | 全 0 |
| 13 | 工作区 vs origin/main：无删除、产品文件零意外回退 | 正确 |
| 14 | 全套最终回归 | 全绿 |
| 15 | implementations/ 未受影响、无二进制入库、12 目录齐全 | 正确 |

### 交叉审查代理追加修复（2026-12-02 第三轮）

独立审查代理最终返回，指出**我上一轮修复引入的 3 个真实缺陷**，均已复现并修复：

| 严重 | 问题 | 复现 | 修法 |
|---|---|---|---|
| 高 | `changed_paths` 改按 commit 并集后**丢失净改动语义**：同一文件先加后删会被误判为「该主干有变化」，给没变化的主干多发不可撤回的 Release；跨主干移动还会给旧主干发版、新主干漏发 | mock：c1 added x、c2 removed x → `plan_auto` 仍输出该主干 | 改为**优先用 compare 的净 diff**（天然抵消）；只有 files 触顶 300 时才退到 commit 级，且按「每文件最后一次状态」抵消，最后一次是 removed 则不算改动 |
| 高 | 逐 commit 取证失败只打告警返回 `[]`，`changed_paths` 返回不完整列表而非 None → `main` 绿色退出并漏发；`total_commits` 超 250 也静默缺块 | mock：commit files 接口返回 `(0, error)` → `changed_paths` 返回 `[]`，rc=0 | `_files_of_commit` 失败返回 None；任一 commit 失败即整次返回 None；比对 `total_commits` 与返回条数，不一致也返回 None |
| 高 | `test_guard.VERSION_RE` 的负向前查只挡「以 CN_TestN 结尾」，`A1_VI_Φ1_CN_Fix_Test1` 被放行，与 `version_guard` 解析口径冲突 | 实测 `VERSION_RE.match('A1_VI_Φ1_CN_Fix_Test1')` 为 True | 改为 `(?!CN(?:_|$))`，整串禁止 `_CN` 段；8 种正反例全对 |

新增 5 条回归用例（`TestChangedPathsNetSemantics` 4 条 + `test_cn_not_allowed_anywhere_in_middle` 1 条），两处反向对照（还原旧正则 / 还原旧并集）均验证会变红。

### 全量复验（本地，未推送）

| 检查 | 结果 |
|---|---|
| `unittest discover` | **111 全过**（首轮 89 → +22 条新增回归） |
| `link_check` | 198 文件 / 623 链接 / 0 失效 |
| `size_guard` | 120 文件 / 0 问题 |
| `version_guard` | 0 问题 / 0 告警 / 33 信息 |
| `test_guard` | 5 个测试版 / 0 问题 |
| `build_test_version --check` | 无漂移 |
| `smoke_test` | 186 文件 / 0 问题（129 秒，原 530 秒） |
| `test_selftest_runner` | 5/5 通过 |
| 反向对照 | 单引号死链、双引号版本号、Ψ 循环层、项数篡改、严格模式、主循环容错、API 三态 —— 7 项全部符合预期 |

## 五之二、PR #102 合并后的跟进（2026-12-04）

PR #102 已于 2026-12-03 合并为 `6391979`，合并后 `release-on-main` 正常触发，发出 3 个 Release（`dircleaner/A1_II_Φ9.2` 正式 + `test/persona/…`、`test/dircleaner/…` 两个测试版），与改动文件精确对应。合并后 main 上 13 项检查 success（`build-implementations` 的 PR/构建 job 按设计未产出结论）。

| 问题 | 成因 | 本次处置 |
|---|---|---|
| PR #102 正文停留在「只做只读审计、不改产品文件」，与实际含 44 处修复不符；标签只有 `area:docs` | 分支后续并入大量脚本/工作流修复，但**标题、正文、标签未同步** | 重写 PR 正文如实说明改动范围、补 `area:ci` 标签、追加说明评论（不重写已合并的历史） |
| `label_pr.py` 的 `RULES` 缺 `MAINTENANCE.md`，该文件会被误归 `area:other` | 规则表按旧文件清单维护，新增根级文档时漏登记 | 补 `MAINTENANCE.md → area:docs`；抽出 `labels_for()` 并新增 `test_label_pr.py`（12 用例）锁定分类 |

**教训（流程）**：PR 在合并前若增补了与标题/正文不符的内容，**必须同步更新标题、正文与标签**。自动标签只按路径分类，既无法纠正描述，也不能替代人工复核 PR 的实际影响面。

## 五之三、`pull_request_target` 工作流 `startup_failure`（✅ 已解决，2026-12-06）

**现象**：`pull_request_target` 触发的两个工作流（「PR 自动打标签」`pr-labeler.yml`、「清理已合并分支」`cleanup-merged-branches.yml`）自 2026-12-03 12:44 起全部报 `startup_failure`（0 个 job）；同一提交上 `pull_request` / `push` 触发的 workflow 全部 success。workflow 文件未改动、YAML 合法、脚本可执行。

**根因**：**GitHub 对公共仓库默认禁止 `pull_request_target` 触发**。失败运行的错误注释原文：`GitHub restricts 'pull_request_target' on public repositories by default. To allow the event trigger, configure an Actions policy.`（见 https://gh.io/securely-using-pull_request_target）。这不是代码缺陷，是仓库级事件策略缺失。

**修复方式（仓库设置在网页端，非代码）**：Settings → Actions → **Policies** → New policy，新建一条 Active 策略：

- 名称：`Allow pull_request_target for PR automation`
- Enforcement status：**Active**；Target workflows：**All workflows**
- 勾选 **Restrict events**，允许事件清单中包含 `pull_request_target`（以及仓库在用的 push / pull_request / schedule 等）

创建时 GitHub 会要求二次身份验证（sudo），需仓库主本人完成。

**验证（2026-12-06）**：用一个最小临时 PR（#107，仅往 README 加一行注释）触发一次真实的 `pull_request_target`，其上的「PR 自动打标签」返回 **completed success**——12-03 以来首次成功。随后关闭 PR #107、删除双远端分支 `test/verify-pr-target` 与本地分支/worktree，无残留。

**注意**：这条策略是**仓库级设置，不在版本库内**，换仓库或迁移需重新配置；历史失败记录（12-03～12-05）不会改写。

## 五之四、D1：`build-implementations` 标签递增失效（已修复，2026-12-04）

合并提交 `6391979` 触发的「构建多语言实现」成功，但「计算标签并创建 Release」最终落到 2026-10-30 的旧标签 `implementations`：脚本把本轮 48 个新 EXE **追加进了旧 Release**（该 Release 附件数由 28 变 76），标签未递增。

**根因**（`build-implementations.yml:449-460` + `:482-500`）：

1. 自动递增靠 `gh release list --limit 100 --json tagName`，**该接口不返回草稿**；
2. 仓库当时已有 125 个 Release，`--limit 100` 把旧的 `implementations` 挤出了返回窗口（另有一个同名草稿也不在列表中），判定分支认为 `implementations` 是「可用的新标签」；
3. `gh release create implementations --draft` 对已存在的 tag **静默成功**，但草稿没有挂到该 tag 上（日志显示它先返回 `untagged-…` 草稿地址）；随后 `gh release upload implementations` 会往**旧正式 Release** 追加附件；
4. 最后 `gh release edit implementations --draft=false` 编辑的是那个 0 附件草稿，step 退出码 0，于是 CI 全绿。

**后果**：`implementations` 正式 Release 混入了 48 个 2026-12-03 的新附件（共 76 个），无法从 Release 入口判断哪些是当前产物。

**修复**（`build-implementations.yml` 的「计算标签并创建 Release」step）：

1. 占用检查改用 `gh api repos/{repo}/releases?per_page=100 --paginate`（含草稿、分页取全），并叠加 `git/matching-refs/tags/implementations`（只有 tag 没有 Release 的情况也算占用）；任一 API 失败直接中止，不再带病继续。
2. `SUFFIX` 显式指定但标签已被占用时快速失败并提示换 suffix，不再依赖 `create` 是否报错。
3. 建草稿后、上传前增加闸门：确认 `draft=true` 且附件数为 0，否则中止——即使前两步判断失效，也拦得住「往旧 Release 追加附件」。

**闸门的二次修正（2026-12-04，线上实测）**：首版闸门读 `releases/tags/$tag`，但**草稿在转正式前没有 git tag，该端点对草稿一律 404**。合并后首次 push main 的构建因此误拦：草稿 `implementations.7` 已建出，闸门 404 退出 1，留下孤儿草稿（已手工删除）。改为在 `releases?per_page=100 --paginate`（含草稿）里按 `tag_name` 精确匹配后，三条路径 mock 实测正确：正常草稿 → 通过；tag 挂到非草稿旧 Release（draft=false, 48 附件）→ 拦截；草稿有残留附件 → 拦截。

**闸门的三次修正（PR #104 合并后实测，2026-12-05）**：二次修正仍失败——`gh release create` 建草稿后**立即**回查列表（1.7 秒后）得到「匹配 0 条」。核查确认草稿本身没问题（之后能查到，tag_name 确为 `implementations.7`，draft=true、0 附件），是**新建草稿在列表接口里存在可见性延迟**，回查列表不可靠。

改为**用创建接口的响应对象原子核验**：`gh api -X POST .../releases`（`-F draft=true`、正文走临时文件 `-F body=@file`）直接返回含 `id / draft / assets` 的对象，不再回查列表。后续上传失败按 `id` 删除草稿、转正式按 `id` PATCH，避免按 tag 操作误伤同名正式 Release。

**验证（mock `gh` + pwsh，六条路径全对）**：正常创建空草稿 → 通过并转正；创建响应非草稿且带附件（id=999, draft=false, 3 附件）→ 拦截退出 1；响应无 id → 退出 1；创建失败 → 退出 1；上传失败 → 按 id 删除草稿退出 1；PATCH 失败 → 保留草稿退出 1。

**遗留**：`implementations` 正式 Release 里混入的 48 个 2026-12-03 新附件未清理（清理与否取决于发布语义，需仓库主决定）；失败 run 留下的草稿 `implementations.7`（id 470058565）需在本 PR 合并前手工删除。

## 五之五、devkit 测试版自检按钮图标缺失导致顶栏错位（已修复，2026-12-05）

**症状**：devkit 测试版 `A1_VI_Φ1_Test1` 顶栏——左上角「版本说明」被挤成竖排错位，右上角主题按钮前出现一串大写 `CHECKLIST` 字母。

**根因**：`test_selftest.js` 的自检按钮用 `innerHTML` 塞了 `<span class="material-symbols-outlined">checklist</span>`。产品已把图标字体**剪枝子集化**，只保留正式版实际用到的连线名（build / settings / bolt …），**`checklist` 不在子集里**。连字缺失时浏览器按普通文本渲染，把 9 个字母按 24px 铺开（实测宽 216px），这条过宽的图标 span 落在 `.title-bar .brand`（flex 容器）里，把整行撑高到 68px，于是同行的「版本说明」被竖直居中错位；那串字母本身就成了右上角的 `CHECKLIST`。

**修复**（`.github/scripts/test_selftest.js`）：自检按钮改为纯文字（`createElement('span')` + `textContent = '自检'`），与其余四个项目的自检按钮一致；去掉 `innerHTML` 也顺带消除了一个注入面。重新运行 `build_test_version.py` 生成 devkit 测试版（其余四个项目自检脚本不含该图标，产物未变）。

**验证**：无头 Chrome 三种宽度（1720 / 1366 / 1280）截图确认「版本说明」单行对齐、右上角只剩橙色「自检」；`test_selftest_runner` 5/5 通过（17+15+15+15+14）；`build_test_version --check` 无漂移；link / size / test_guard 均 0 问题。



## 六、维护约定

**每次改动都必须更新本文件**，具体：

1. **改了规则或结构**（新增项目、改目录约定、改发布流程）→ 更新「一、仓库全貌」与「二、守卫与检查」。
2. **修掉了一个已知问题** → 在「三、本次审计结论」对应条目上标 ✅ 并注明修复方式与提交号；或在「五、待办清单」勾掉。
3. **发现了新问题** → 追加到「三」的对应严重度分组，并同步进「五」的待办。
4. **确认了「不是问题」** → 追加到「三、审计确认无问题的项」或「四、有意为之」，避免后续会话重复排查。
5. **每次审计后**更新文件顶部的「最近更新」日期与「记录时所在分支」。

不要在本文件里写「怎么做」（那是 `CLAUDE.md` 的职责），只写「现在是什么状态、还欠什么」。
