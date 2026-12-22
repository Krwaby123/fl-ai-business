# 文档同步提醒（Antigravity Stop Hook）

> **新项目默认不装。** 下文是旧版仓内布局，会向代码仓写入文件，不属于零侵入接入步骤。已安装的项目保留原 Hook、配置和路径。无论是否安装，收尾都要核对 01、04 和需求台账。
> **支持协议范围**：当前脚本与 `hooks.json` 仅适配 **Antigravity `Stop` Hook 协议**（依赖 `continuationActive`、`terminationReason` 与 `{"decision": "continue"}` 协议），**不直接通用 Claude Code / OpenAI Codex CLI / Gemini CLI**。

## 工作原理

`doc_sync_guard.py` 在正常结束回复前只读检查近期改动。它只能提示可能的遗漏，不能判断需求归属、业务拍板或文档内容是否正确。

1. **筛选候选改动**：以只读安全参数执行 `git --no-optional-locks -c core.quotepath=false -c diff.autoRefreshIndex=false -c core.fsmonitor=false status --porcelain --untracked-files=all`（展开新建未跟踪目录，且不刷新 `.git/index`），筛查最近 30 分钟内修改过的业务源码（默认 `src/main/`、`src/`）及仓库内 `.sql` DDL 脚本（默认 `ddl_extensions: [".sql"]`，自动排除 `src/test/`、`.ai-scratch/` 及 `RL-B10` 本机禁提文件，避免对前几天遗留脏文件误报）。
2. **匹配候选需求**。在各需求的 `01` 和 `02` 中查文件名或词干，仅唯一命中时提示候选。历史需求也可能引用同一文件，须核实归属。
3. **按时间提醒**。台账对照最新改动，每个候选需求的 `01` 或 `04` 对照该需求自己的最新改动，默认宽限 90 秒。
   - 全部无法匹配时，只检查是否有任一需求近期更新过 `01` 或 `04`。仅部分匹配时未匹配的文件没有归属保证。
   - 先写文档后改代码也可能触发。已同步或事实未变可直接结束，不改无关需求，不刷新时间戳。
4. **每轮回复结束时最多提醒一次**，在默认的 30 分钟窗口内，后续回复仍可能重复提醒。返回 `{"decision": "continue", "reason": "..."}` 供当轮复核。已续跑或非正常结束时返回 `allow`。未安装 Hook 的项目仍按项目规则核对。

---

## 旧版仓内布局（仅供维护已有 Hook 时核对）

### 第 1 步：复制文件到业务代码仓库 `.agents/`
```text
<your-repo>/
└── .agents/
    ├── hooks.json
    ├── doc_sync_guard.json        # 可选：项目本地配置（见下方）
    └── hooks/
        └── doc_sync_guard.py
```

> **命令路径与工作目录说明**：Antigravity 执行 `hooks.json` 命令时，默认将启动目录设为 **`hooks.json` 所在目录**（即 `<your-repo>/.agents/`），因此模板中的相对命令 `"python -B -X utf8 hooks/doc_sync_guard.py"` 会直接解析到 `.agents/hooks/doc_sync_guard.py`，**无需改成 `.agents/hooks/...` 或手填绝对路径**。macOS / Linux 无 `python` 命令时替换为 `python3`。

#### 与 `fl-ai-universal` 的 `guard_diff_hook.py` 共存方式

若同一业务仓还挂载了通用仓的裸 `git diff` 硬拦截 Hook（`PreToolUse`），两者共用 `<your-repo>/.agents/hooks.json` 时必须以**同级顶层命名键共存**，严禁整份覆盖已有配置（`<UNIVERSAL_REPO>` 替换为本机 `fl-ai-universal` 绝对路径）：

```json
{
  "doc-sync-guard": {
    "Stop": [
      {
        "type": "command",
        "command": "python -B -X utf8 hooks/doc_sync_guard.py",
        "timeout": 10
      }
    ]
  },
  "guard-raw-diff": {
    "PreToolUse": [
      {
        "matcher": "run_command",
        "hooks": [
          {
            "type": "command",
            "command": "python -B -X utf8 \"<UNIVERSAL_REPO>/scripts/guard_diff_hook.py\" --protocol antigravity"
          }
        ]
      }
    ]
  }
}
```

### 第 2 步：配置文档库路径（二选一，环境变量优先）

- **方式 A（推荐）：配置环境变量**
  ```bash
  # Windows PowerShell
  $env:AI_WORKFLOW_DOCS_ROOT = "D:\your-project-docs"

  # macOS / Linux
  export AI_WORKFLOW_DOCS_ROOT="/path/to/your-project-docs"
  ```
- **方式 B：在 `.agents/doc_sync_guard.json` 中配置**（建议加入 `.gitignore`，避免提交本机路径）
  ```json
  {
    "docs_root": "D:/your-project-docs",
    "source_prefixes": ["src/main/", "src/"],
    "ddl_extensions": [".sql"],
    "extra_ignored_patterns": ["(^|/)settings_local\\.py$"],
    "recent_edit_window_seconds": 1800,
    "doc_sync_grace_seconds": 90
  }
  ```

> JSON 损坏会向 `stderr` 告警并忽略该文件。若环境变量仍提供有效文档库，会按默认规则继续检查；没有有效文档库则返回 `allow`。可用 `extra_ignored_patterns` 追加忽略项，或用 `ignored_path_patterns` 整体替换。

---

## 手动卸载、异常行为与单元测试

- **手动卸载**：先打开 `<your-repo>/.agents/hooks.json`，删除顶层 `"doc-sync-guard"` 键并保存（若仅临时停用，可在该键下添加 `"enabled": false`），再删除 `.agents/hooks/doc_sync_guard.py` 与可选的 `.agents/doc_sync_guard.json`。注意：`fl-ai-universal` 的 `setup_project.py --remove-global` **不会清理手工配置的业务仓 Hook**。
- **异常放行说明**：在 Antigravity 中，用户与工作区级 `hooks.json` 发生脚本缺失或非零退出码时默认 **fail-open**（仅记错误日志，不会像 Claude Code / Codex 将退出码 `2` 视作拒绝执行命令）；但卸载或迁移脚本前仍应先解绑配置键，避免持续刷错误日志。
- **运行 Hook 单元测试**：
  ```bash
  python -B -X utf8 -m unittest discover -s hooks -p "test_*.py" -v
  ```
