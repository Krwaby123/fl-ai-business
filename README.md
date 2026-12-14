# fl-ai-business

**企业级后端、数据库与多需求长周期业务研发的 AI 协作工作流体系。**

目标不是让 AI 写得更快，而是在强约束生产研发中做到：**不失忆、不跑偏、不造假、不漏同步文档、不爆上下文、不把生产炸了。**

> **双仓怎么选**
> - **通用底座 / 非业务项目**：使用姐妹仓 **`fl-ai-universal`** —— 含 6 条通用 `AGENTS.md`、去业务化多模型规范、支持 `--global` / `--remove-global` 的自动接入脚本 `setup_project.py`（配冷区 `AI_SETUP.md`）、12 KB 只读预算守卫 `safe_diff.py`、可选跨客户端裸 `git diff` 硬拦截 Hook `guard_diff_hook.py` 与可选非阻断复习技能。
> - **企业后端 / 数据库 / 多需求发版**：使用本仓 **`fl-ai-business`** —— 仅项目级叠加需求四件套、热冷台账、`Stop` 同步门禁钩子、发版规范与 Java / SQL 静态守卫 `scripts/agent_guard.py`。

---

## 给 AI 的按需导航

读完本 `README.md` 即可开工。**严禁一次性通读本仓其余 `.md` 文件**；优先直接调用脚本，冷区文档只在命中对应场景时按需点读。macOS / Linux 若无 `python` 命令，自动改用 `python3`。

| 当前业务场景 | 直接动作或点读文档 | 省 Token 与防坑要点 |
| :--- | :--- | :--- |
| **省上下文看改动 / 跨模型复审** | `python -X utf8 "<fl-ai-universal>/scripts/safe_diff.py" --repo .` | 不碰暂存区、UTF-8 硬封顶 12 KB、非 Git 自动降级；可选 `guard_diff_hook.py` 与只读边界见 `fl-ai-universal/scripts/README.md` |
| **改完代码或文档做静态自检** | `python -B -X utf8 scripts/agent_guard.py --mode diff` | SQL 禁 `DROP TABLE`、注释卫生、受保护文件、UTF-8、单测卫生、杂文件与 30 秒契约卡全由脚本拦截 |
| **接入企业业务仓行为宪法** | 复制根目录 [AGENTS.md](AGENTS.md) 到目标业务仓 | 极简根模板，含数据库只读、双路口人脑沉淀与热冷文档区；仅项目级生效，非业务项目请用 `fl-ai-universal` |
| **复杂需求开启多模型联调** | 按需点读 [multi-agent/多模型协同评审与编码提示词规范.md](multi-agent/多模型协同评审与编码提示词规范.md) | 含查库红线、文档独占与三态放行；单工具子代理或轻量复审可直接取用第三章评审原则 |
| **建需求库 / 交测自检 / 备发版** | 按需点读 [common/需求开发通用流程.md](common/需求开发通用流程.md)、[common/代码自检与上线前核查清单.md](common/代码自检与上线前核查清单.md)、[release/上线前发布批次规范.md](release/上线前发布批次规范.md) | 热区仅读台账与当前 `01`，其余全放冷区按需查阅 |

---

## 设计原则与消融实证

长期在企业级 Java 业务仓实践中发现：**上下文里最烧 Token 的是 AI 盲读进去的长文档与全量 diff，且纯文档规矩会静默失效**。在 4,700+ 源码文件的真实 Java 仓上完成 **18 组盲法消融评估**（详见 [CHANGELOG.md](CHANGELOG.md)）：全量文档与 46 个技能（319 文件 / 1.37 MB）中 **99.69% 从未被打开**，反而导致输入 Token **+41%**、耗时 **+97%**、完成率仅 **16.7%**；改为「极简 `AGENTS.md` + 守卫脚本与单测入口」后，完成率升至 **100%**、中位耗时减半且零违规。基于此将全领域通用能力拆入 `fl-ai-universal`，本仓专注企业业务研发。

## 核心解决的 7 个痛点

| 痛点 | 本工作流的解法 |
| :--- | :--- |
| **1. 上下文爆炸与口径漂移** | **热冷分离 + 单点真相**：`需求台账.md` 唯一管进度与基线，`01-需求与设计.md` 原地覆盖，过程与历史沉入冷区按需读 |
| **2. 纯文档规矩拦不住违规** | **Rules-as-Code**：[scripts/agent_guard.py](scripts/agent_guard.py) 硬拦截 SQL/注释/受保护文件/编码/单测/死链/契约卡/杂文件等 10 类规则 |
| **3. 改完代码漏同步文档** | **自动化 `Stop` 钩子**：[hooks/doc_sync_guard.py](hooks/doc_sync_guard.py)（Antigravity 协议）在修改源码未同步文档时收尾自动提醒 |
| **4. 顺风局盲区与隐蔽 Bug** | **对抗式自检门禁**：交测与发版前强制逐条过筛 [common/代码自检与上线前核查清单.md](common/代码自检与上线前核查清单.md) |
| **5. 单模型盲点与多模型扯皮** | **三角色协同 `v2.4` + `safe_diff.py`**：三态放行、中立两问防无底洞、复审豁免锁与负责人直通低耗同步 |
| **6. 上线前文档杂乱难核对** | **扁平发布批次**：按 [release/上线前发布批次规范.md](release/上线前发布批次规范.md) 先过《上线前确认单》再生成固定结构发布包 |
| **7. AI 全包导致人对业务黑盒** | **双路口非阻断人脑沉淀**：交互拍板前纯文本交「30秒人话契约卡」（首项自己话复述目标/前提/不做边界 + 表/枚举/流转/3 条底线）；编码与挂机绝不自动弹窗，仅主动喊“考我两题”时出 15 秒选择题 |

---

## 仓库目录结构与全流程

```text
fl-ai-business/
├── README.md                                  # 总览、按需导航与落地指南
├── CHANGELOG.md                               # 完整版本演进与 v2.2 消融数据
├── AGENTS.md                                  # 放入业务仓根目录的极简 AI 行为红线模板
├── scripts/
│   ├── README.md                              # 10 类规则清单、命令行用法与存量基线配置
│   ├── agent_guard.py                         # 零依赖 Python 3 静态守卫
│   └── test_agent_guard.py                    # agent_guard.py 独立单元测试
├── hooks/
│   ├── README.md                              # Antigravity Stop 钩子接入、共存与卸载说明
│   ├── hooks.json                             # Antigravity 钩子配置模板
│   ├── doc_sync_guard.py                      # 文档同步门禁脚本
│   └── test_doc_sync_guard.py                 # doc_sync_guard.py 单元测试
├── common/                                    # 公共底座规范与模板（复制到 <docs-root>/common/）
├── templates/requirement/                     # 单需求四件套模板（01～04 + materials/原始需求与原话.md）
├── release/上线前发布批次规范.md              # 生产发布批次基石规范
└── multi-agent/多模型协同评审与编码提示词规范.md  # 企业业务版多模型联调与评审规范
```

```text
[0. 建底座]  文档库放 common/；业务仓放 AGENTS.md + scripts/agent_guard.py + .agents/hooks/doc_sync_guard.py
     ▼
[1. 接需求]  复制 templates/requirement/ 新建 <日期>-<简称>/，原话锁进 materials/原始需求与原话.md
     ▼
[2. 设与审]  写 01 顶部 30 秒契约卡；复杂需求按 multi-agent 跑 S1→S2 主控 ↔ 红队只读评审
     ▼
[3. 编与测]  S3 落地 → agent_guard.py --mode diff + 离线单测 → S4a/S4b 复审 → 对抗自检（Stop 钩子兜底文档同步）
     ▼
[4. 备上线]  按 上线前发布批次规范.md 先出《上线前确认单》→ 人工确认后生成扁平发布包 → 上线后封存回写台账
```

---

## 5 分钟在新项目落地

### 第 1 步 · 建独立文档库（避免过程文档污染代码 Git）
- 复制 `common/` 到 `<docs-root>/common/`，将 `*.template.md` 去掉 `.template` 后按项目填充；
- 复制 `release/上线前发布批次规范.md` 到 `<docs-root>/发布批次/`，复制 `multi-agent/多模型协同评审与编码提示词规范.md` 到 `<docs-root>/工具类文档/`；
- 新建 `<docs-root>/需求记录/` 与 `<docs-root>/过旧文档梳理（永久不读）/`，每次接新需求复制 `templates/requirement/`。

### 第 2 步 · 业务代码仓放入宪法、守卫与钩子
- 复制根目录 `AGENTS.md` 到业务仓根目录，替换 `<docs-root>` 与离线单测命令（若客户端不原生读 `AGENTS.md`，如仅识别 CLAUDE.md 或 Cursor 规则目录，加一行薄引用指向 `AGENTS.md`）；
- 复制 `scripts/agent_guard.py` 与 `scripts/test_agent_guard.py` 到业务仓 `scripts/`；存量项目按 [scripts/README.md](scripts/README.md) 配置 `<your-repo>/.agents/agent_guard.json` 基线白名单；
- 若使用 Antigravity，按 [hooks/README.md](hooks/README.md) 配置 `<your-repo>/.agents/hooks.json` 与 `<your-repo>/.agents/hooks/doc_sync_guard.py`。

### 第 3 步 · 日常节奏与必跑命令
- **开工**：只读 `<docs-root>/common/需求台账.md` + 当前需求的 `01-需求与设计.md`；改完必跑守卫与单测（macOS / Linux 替换 `python` 为 `python3`）：

```bash
python -B -X utf8 scripts/agent_guard.py --mode diff
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py" -v
```

> 若在 `fl-ai-business` 工具仓本身维护 Hook 脚本，再额外执行 `python -B -X utf8 -m unittest discover -s hooks -p "test_*.py" -v`（业务项目只部署 `<your-repo>/.agents/hooks/doc_sync_guard.py`，无需在业务仓执行该命令）。

### 与 `fl-ai-universal` 配合及老项目安全升级
- **双仓分工不重复**：已安装 `fl-ai-universal --global` 的用户，业务项目直接使用本仓 `AGENTS.md`（通用全局规则已约定“项目规则优先”），**切勿对已有业务版 `AGENTS.md` 再跑默认 `setup_project.py --target` 重复追加通用底线**。
- **按需单装复习技能**：若仅想为业务仓项目级安装 `human-sync-gate` 而不动业务版 `AGENTS.md`，显式执行：
  ```bash
  python -B -X utf8 "<fl-ai-universal>/scripts/setup_project.py" --target "<your-repo>" --skip-agents --with-human-sync
  ```
- **老项目升级与边界**：已有业务项目升级 `AGENTS.md` 时按段落增量合并，保留项目定制条款；企业规则**仅项目级生效、不做全局安装**；`fl-ai-universal` 的 `setup_project.py --remove-global` **不会清理手工注册的 Hook**（卸载前请分别按 `hooks/README.md` 与 `fl-ai-universal/scripts/README.md` 解绑）。

---

## 版本演进与许可

- **当前版本 `v2.8`**：对齐通用仓 Gate 1 自己话复述契约卡与双仓接入指南，修复 `01` 模板父标题劫持、业务仓部署态死链与 `Stop` 钩子未跟踪目录漏检，加固全量 Git 只读调用并新增 `hooks/test_doc_sync_guard.py`。完整 `v1.0`–`v2.8` 演进记录与 `v3.0` 方向见 [CHANGELOG.md](CHANGELOG.md)。
- **License**：[MIT](LICENSE) © Krwaby123
