# 文档同步自动门禁钩子（`Stop` Hook）

> 解决 AI 改完业务源码后“顺手忘了更新需求文档与需求台账”的老大难问题。
> **支持协议范围**：当前脚本与 `hooks.json` 仅适配 **Antigravity `Stop` Hook 协议**（依赖 `continuationActive`、`terminationReason` 与 `{"decision": "continue"}` 协议），**不直接通用 Claude Code / OpenAI Codex CLI / Gemini CLI**。

## 工作原理

`doc_sync_guard.py` 挂载在 Antigravity 的 `Stop` 生命周期钩子上（在 AI 准备结束本轮回复前自动触发，纯本地只读校验，耗时通常 `< 200ms`）：

1. **只拦截真正的业务源码与 DDL 改动**：以只读安全参数执行 `git --no-optional-locks -c core.quotepath=false -c diff.autoRefreshIndex=false -c core.fsmonitor=false status --porcelain --untracked-files=all`（展开新建未跟踪目录，且不刷新 `.git/index`），筛查最近 30 分钟内修改过的业务源码（默认 `src/main/`、`src/`）及仓库内 `.sql` DDL 脚本（默认 `ddl_extensions: [".sql"]`，自动排除 `src/test/`、`.ai-scratch/` 及 `RL-B10` 本机禁提文件，避免对前几天遗留脏文件误报）。
2. **零硬编码动态匹配归属需求**：自动扫描 `<docs-root>/需求记录/*/(01-需求与设计.md, 02-开发清单.md)`，根据本次改动源码的文件名/词干自动反查它归属哪个需求目录。
3. **校验最后修改时间（带 90 秒并发宽限窗口）**：
   - 检查 `<docs-root>/common/需求台账.md` 是否已同步更新；
   - 检查归属需求的 `01-需求与设计.md` 或 `04-变更记录.md` 是否已同步更新（若为全新类无法唯一匹配，则要求至少任意 1 个需求的 `01`/`04` 已同步）。
4. **未同步则自动拦截**：返回 `{"decision": "continue", "reason": "【文档同步门禁】..."}`，驱动 AI 当轮补齐文档后再结束；当次已被续跑（`continuationActive=true`）或非正常结束时自动放行，防止死循环。

---

## 快速接入（2 步）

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

> 若 `AI_WORKFLOW_DOCS_ROOT` 与 `doc_sync_guard.json` 均未配置，脚本会安全返回 `{"decision": "allow"}`；若 `doc_sync_guard.json` JSON 语法损坏，会向 `stderr` 输出诊断警告并保持 fail-open，不阻塞正常开发。非 Java 业务仓可通过 `extra_ignored_patterns`（追加）或 `ignored_path_patterns`（全量覆盖）忽略本地配置文件。

---

## 手动卸载、异常行为与单元测试

- **手动卸载**：先打开 `<your-repo>/.agents/hooks.json`，删除顶层 `"doc-sync-guard"` 键并保存（若仅临时停用，可在该键下添加 `"enabled": false`），再删除 `.agents/hooks/doc_sync_guard.py` 与可选的 `.agents/doc_sync_guard.json`。注意：`fl-ai-universal` 的 `setup_project.py --remove-global` **不会清理手工配置的业务仓 Hook**。
- **异常放行说明**：在 Antigravity 中，用户与工作区级 `hooks.json` 发生脚本缺失或非零退出码时默认 **fail-open**（仅记错误日志，不会像 Claude Code / Codex 将退出码 `2` 视作拒绝执行命令）；但卸载或迁移脚本前仍应先解绑配置键，避免持续刷错误日志。
- **运行 Hook 单元测试**：
  ```bash
  python -B -X utf8 -m unittest discover -s hooks -p "test_*.py" -v
  ```
