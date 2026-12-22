# AI 接入与无损升级手册（`fl-ai-business`）

> 用户把本仓库发给你，要求拉取、接入企业业务项目或升级已有业务项目中的 `fl-ai-business` 规则/守卫/钩子时按本文件执行。普通代码开发与评审无需加载。

---

## 一、执行前提与红线

1. **跨平台**：需本机 Python 3；macOS / Linux 无 `python` 时改用 `python3`。
2. **仅项目级叠加，不做全局安装**：本仓是企业后端/数据库/多需求研发增量层，只落地到具体业务代码仓与独立文档库 `<docs-root>`；通用全局规则由姐妹仓 `fl-ai-universal` 管理。
3. **区分本仓自用与分发模板**：给业务项目放置 `AGENTS.md` 时，必须使用 [templates/AGENTS.md](templates/AGENTS.md)，**严禁复制本仓根目录的 `AGENTS.md`**（那是维护 `fl-ai-business` 自身用的）。
4. **保护项目定制与业务文档**：不擅自 `git init`；绝不把 `fl-ai-business` 自身当目标业务仓；**严禁整份覆写目标业务仓已有的 `AGENTS.md`、`.agents/agent_guard.json`、`.agents/doc_sync_guard.json`，以及 `<docs-root>` 下任何已有业务台账、决策记录、需求目录与发布包**。
5. **先预览确认再落盘**：首次接入或升级已有项目前，必须先盘点现状、列出“将更新项 / 保留不动项”并获用户确认后再修改文件。

---

## 二、安全拉取与无损升级流程（用户说「拉取最新版 / 升级 / 同步 `fl-ai-business`」时执行）

1. **安全拉取本仓**：先在本仓执行 `git status --porcelain`。
   - 有未提交改动时**立即停手**告知用户，严禁强拉、覆盖或自动 `stash`。
   - 工作区干净时仅执行 `git pull --ff-only`；若分支分叉无法快进，停手交用户处理。
2. **只读盘点目标项目现状**：检查目标业务仓中现有的 `AGENTS.md`、`scripts/agent_guard.py`、`scripts/test_agent_guard.py`、`.agents/hooks/doc_sync_guard.py`、`.agents/hooks.json`，以及 `<docs-root>/common/` 与 `<docs-root>/发布批次/` 中已存在的方法论文档。记录本次涉及的文件版本或内容摘要，保留盘点后出现的本地变化，落盘前按差异重新核对。
3. **输出更新计划并等待确认**：用 3～5 行大白话列出：
   - **项目 `AGENTS.md`**：对照 [templates/AGENTS.md](templates/AGENTS.md) 按段落增量合并新增/优化的红线，原样保留项目 `<docs-root>`、离线单测命令与项目专属条款；
   - **守卫与钩子脚本**：分别对照本仓 `scripts/agent_guard.py`、`scripts/test_agent_guard.py` 和 `hooks/doc_sync_guard.py`。先比当前版，相同则跳过。再用本仓 `git log --format=%H -- <脚本路径>` 定位已发布旧版，用 `git show <提交>:<脚本路径>` 读取原文。只统一 CRLF/LF，全文一致的官方旧副本才列为可替换。无匹配、历史不全或有自改时默认保留，展示差异后由用户决定。合并时重点保留项目白名单、源码路径、测试入口和专属规则。`agent_guard.py` 与 `test_agent_guard.py` 成对处理，保留守卫时也保留配套单测，合并时先合并守卫，再合并单测。
   - **方法论文档**（`需求开发通用流程.md`、`代码自检与上线前核查清单.md`、`上线前发布批次规范.md`）：仅在用户确认后按差异同步；
   - **绝对不动项**：`.agents/agent_guard.json`、`.agents/doc_sync_guard.json`、`.agents/hooks.json` 中其他 Hook 键，以及 `<docs-root>` 下全部业务数据文档（`需求台账.md`、`开发环境信息.md`、`决策记录.md`、所有需求与发布目录）。
4. **执行与实跑验收**：获确认后按清单落盘，在目标业务仓实跑：
   ```bash
   python -B -X utf8 scripts/agent_guard.py --mode diff
   python -B -X utf8 -m unittest discover -s scripts -p "test_*.py" -v
   ```
   核对分发规则的文档入口、项目原有命令与白名单仍可用。有外置库时按部署后的实际名称复核流程、核查清单与发布规范的链接。任何未升级或未验证项单列说明。
   用 2～3 句汇报实际更新的文件、保留项与实跑结果。

---

## 三、首次接入新业务项目流程

1. **确保本仓最新**：本机没有则克隆到独立工具目录（与日常项目同级）；已有则按上方第 1 步做干净工作区 `git pull --ff-only`。
2. **确认 3 项接入信息**：向用户确认 ① 业务代码仓路径；② 独立文档库 `<docs-root>` 路径（避免过程文档污染代码 Git；轻量项目也可暂不建）；③ 是否使用 Antigravity 且启用可选 `Stop` 文档同步钩子。
3. **分步落盘**（确认后再执行）：只新建缺失项。目标已有同名规则、脚本、配置或正式文档时，按第二节先盘点和合并，不覆盖。未启用文档库时省略模板第 5 条及文档 Hook。
   - **文档库 `<docs-root>`**（如启用）：复制 `common/` 到 `<docs-root>/common/` 并把 `*.template.md` 去 `.template` 按项目填充；复制 `release/上线前发布批次规范.md` 到 `<docs-root>/发布批次/`；新建 `<docs-root>/需求记录/` 与 `<docs-root>/过旧文档梳理（永久不读）/`。
   - **业务代码仓**：
     - 复制 [templates/AGENTS.md](templates/AGENTS.md) 为业务仓根目录 `AGENTS.md`，替换 `<docs-root>`、`<fl-ai-universal>` 与离线单测命令（若客户端不原生读 `AGENTS.md`，可补一行薄引用指向 `AGENTS.md`）；
     - 复制 `scripts/agent_guard.py` 与 `scripts/test_agent_guard.py` 到业务仓 `scripts/`；存量老项目按 [scripts/README.md](scripts/README.md) 配置 `.agents/agent_guard.json` 白名单；
   - **可选 Antigravity `Stop` 钩子**：按 [hooks/README.md](hooks/README.md) 配置 `.agents/hooks.json` 与 `.agents/hooks/doc_sync_guard.py`。若业务仓 `.agents/hooks.json` 已有 `"guard-raw-diff"` 等其他顶层键，必须**同级键合并，严禁覆盖**。
4. **实跑验收**：同第二节第 4 步，另核实路径占位符已替换，并说明已接入组件与卸载方法。

---

## 四、与 `fl-ai-universal` 配合及手动卸载

- **双仓不重复追加**：已安装 `fl-ai-universal --global` 的用户，通用全局规则已约定“项目规则优先”，业务项目直接放本仓 [templates/AGENTS.md](templates/AGENTS.md) 即可，**切勿对已有业务版 `AGENTS.md` 再跑 `fl-ai-universal/scripts/setup_project.py --target` 首次追加**（后续在通用仓运行 `--update` 时，因业务版 `AGENTS.md` 不含 `fl-ai-universal` 托管块，通用仓脚本会安全跳过、不会覆写）。
- **手工卸载钩子**：`fl-ai-universal` 的 `setup_project.py --remove-global` **不会清理业务仓手工配置的 Hook**；移除或停用文档同步钩子请先按 [hooks/README.md](hooks/README.md) 从 `.agents/hooks.json` 解绑 `"doc-sync-guard"` 键再删脚本。
