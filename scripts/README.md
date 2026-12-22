# 企业业务代码静态守卫脚本（Rules-as-Code）

> 核心原则：**凡是能用脚本、linter、类型或单测自动检查出的规矩，就不要写成大段自然语言堆在 `AGENTS.md` 或 skills 里靠 AI 自觉。**
> **跨仓只读看改动 / 防万行大文件爆上下文与裸 `git diff` 拦截**：已独立维护于全领域通用姐妹仓 `fl-ai-universal`（直接运行 `python -X utf8 "<fl-ai-universal>/scripts/safe_diff.py" --repo .`，严格只读不碰暂存区、UTF-8 字节硬封顶 12 KB、非 Git 自动降级，无需在业务仓维护重复副本）。如需查看 `safe_diff.py` 已知只读边界（含仅看暂存区用 `git diff --cached --stat`）或挂载可选跨客户端 `guard_diff_hook.py` 硬拦截 Hook，详见 `fl-ai-universal/scripts/README.md`。

## `agent_guard.py` 检查范围

| 规则 ID | 级别 | 替代了哪类纯文档规矩 |
|---|---|---|
| `sql-ddl` | `ERROR` | 跨行检查 `DROP TABLE`、`TRUNCATE` 和未用 `IF NOT EXISTS` 的 `CREATE TABLE`。跳过常见注释和字符串。严格模式检查建表文件是否包含 `PRIMARY KEY`，多张表或后续 `ALTER` 需逐表复核 |
| `sql-dml` | `WARN` | 以分号分隔的普通 `UPDATE`、`DELETE` 缺少外层 `WHERE` 时提醒人工确认影响范围。子查询中的条件不算外层条件 |
| `comment-hygiene` | `ERROR` | 拦截新增注释中的「冗余」「便于排查」「与现有风格一致」、内部需求编号（`需求一`/`需求2`）及 `（TABLE.COL）` 冗余括注（按文件类型精确识别注释，避免 `.py` 字符串中的 `//` 误报） |
| `protected-files` | `ERROR` | 拦截 Git 暂存区中的本机启动/构建/配置文件（`Application.java`、`pom.xml`、`bootstrap.*`、`application*`、`logback*`） |
| `encoding-mojibake` | `ERROR` | 拦截非 UTF-8 编码或新增代码中的 `\uFFFD` 乱码替换符 |
| `test-hygiene` | `ERROR`/`WARN` | 拦截单元测试中依赖 `System.nanoTime()`/`currentTimeMillis()` 的脆弱墙钟耗时断言；提示避免 `ReflectionTestUtils.setField` |
| `numeric-precision` | `ERROR` | 拦截 `new BigDecimal(double 字面量)` 精度构造陷阱 |
| `new-class-has-test` | `ERROR` | 要求新增核心业务类（未跟踪与已暂存新类均覆盖，如 `action/`、`support/`、`service/impl/`）同步提供对应 `*Test.java` |
| `doc-links` | `ERROR` | 校验 `AGENTS.md`、`README.md` 中反引号引用的仓库相对路径是否真实存在（`--mode diff` 改动根文档时也会即时触发） |
| `contract-card` | `ERROR` | 校验 `01-需求与设计.md` 顶部包含「30秒人话契约卡」、非空行数不超过上限（默认 35 行）且不泄漏 Java/XML 代码类名，防人脑被技术密文挡在门外 |
| `stray-temp-files` | `ERROR` | 拦截工作区残留的未跟踪临时/调试/备份杂文件（`tmp*`/`temp*`/`debug*`/`scratch*`/`*.bak`/`*.orig` 以及 `.ai-scratch/`、`tmp/`、`scratch*/` 目录内残留），不误伤 `templates/`、`Template*.java`、`DebugController.java` |

> **拒绝静默假绿**：`--files` 传入不存在路径报 `input-path` 错误；`.agents/agent_guard.json` 损坏报 `config` 错误；`--mode diff`/`--mode all` 遇到非 Git 或损坏 `.git` 仓报 `git-status` 错误；兼容尚无首次 commit（unborn `HEAD`）的新仓。

警告不改变退出码。SQL 静态检查不执行 SQL，无法证明过滤条件有效或脚本可上线。含 CTE、动态 SQL、存储过程或特殊方言时需人工核对。

## 使用方式

`--mode diff` 检查相对 HEAD 的本地改动和未跟踪文件，不复查已经提交的批次。`--files` 读取指定磁盘文件的全文，至少传一个实际文件路径，不检查 Git 暂存区或新增类的配套测试。外置设计文档和发布 SQL 需显式传入。

```bash
# 1. 仅校验当前改动与新增文件（日常编码 / 提交前推荐）
python -B -X utf8 scripts/agent_guard.py --mode diff

# 2. 全仓基线扫描 + 文档死链校验（支持 CI / JSON 输出）
python -B -X utf8 scripts/agent_guard.py --mode all --json

# 3. 对指定文件严格校验（亦可用于校验独立文档库 <docs-root> 下的 01-需求与设计.md；
#    不依赖当前目录是 Git 仓，路径不存在时直接报 input-path ERROR）
python -B -X utf8 scripts/agent_guard.py --files db/new_table.sql src/main/java/Demo.java
python -B -X utf8 scripts/agent_guard.py --files "<docs-root>/需求记录/<目录>/01-需求与设计.md"

# 4. 运行守卫脚本自身的单元测试
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py" -v
```

## 存量项目渐进接入（基线棘轮）

老项目若已有历史遗留 SQL 或乱码文件，可在业务仓库 `.agents/agent_guard.json` 中登记存量白名单（历史项降为 `WARN`，**任何新增/修改仍按 `ERROR` 严格拦截**）：

```json
{
  "legacy_sql_drop_allowlist": ["src/main/resources/db/legacy_init.sql"],
  "legacy_sql_bare_create_allowlist": [],
  "legacy_mojibake_allowlist": [],
  "legacy_contract_card_allowlist": [],
  "contract_card_max_lines": 35,
  "protected_patterns": ["(^|/)Application\\.java$", "(^|/)pom\\.xml$"],
  "stray_temp_dir_patterns": ["^\\.ai-scratch$", "^(?:tmp|temp|scratch)(?:[._-].*)?$"],
  "require_test_for_new_business_classes": true
}
```
