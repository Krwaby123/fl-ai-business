# fl-ai-business

> **让 AI 帮你接入或无损升级**：首次接入把本仓地址发给任意 AI，说「拉取/看下 `fl-ai-business`，帮我接入当前业务项目」；已有业务项目更新时说「拉取最新版 `fl-ai-business`，按差异帮我安全升级」，AI 会保留你的项目定制条款与业务文档。
> **给执行接入或升级的 AI**：收到拉取、接入或升级 `fl-ai-business` 请求时，必须先读取 [AI_SETUP.md](AI_SETUP.md)，严格按安全拉取、只读盘点与保护定制红线执行；普通开发与评审无需加载。

**企业级后端、数据库与多需求长周期业务研发的 AI 协作工作流体系。**

目标不是让 AI 写得更快，而是在强约束生产研发中做到：**不失忆、不跑偏、不造假、不漏同步文档、不爆上下文、不把生产炸了。**

> **双仓怎么选**
> - **通用底座 / 非业务项目**：使用姐妹仓 **`fl-ai-universal`** —— 含 6 条通用模板 `fl-ai-universal/templates/AGENTS.md`、多模型评审与交接主规范 `multi-agent.md`、支持 `--global` / `--remove-global` 与指纹无损一键 `--update`（`--expect-plan` 锁内验签）的 `setup_project.py`（配 `AI_SETUP.md`）、12 KB 只读预算守卫 `safe_diff.py`、仓外交接守卫 `handoff.py` 与可选跨客户端裸 `git diff` 硬拦截 Hook `guard_diff_hook.py`。
> - **企业后端 / 数据库 / 多需求发版**：使用本仓 **`fl-ai-business`** —— 仅项目级叠加业务根模板 [templates/AGENTS.md](templates/AGENTS.md)、需求四件套、热冷台账、`Stop` 同步门禁钩子、发版规范与静态守卫 [scripts/agent_guard.py](scripts/agent_guard.py)。

---

## 给 AI 的按需导航

读完本 `README.md` 即可开工。**严禁一次性通读本仓其余 `.md` 文件**；优先直接调用脚本，冷区文档只在命中对应场景时按需点读。macOS / Linux 若无 `python` 命令，自动改用 `python3`。

| 当前业务场景 | 直接动作或点读文档 | 省 Token 与防坑要点 |
| :--- | :--- | :--- |
| **省上下文看改动 / 跨模型复审** | `python -X utf8 "<fl-ai-universal>/scripts/safe_diff.py" --repo .` | 不碰暂存区、UTF-8 硬封顶 12 KB、只看范围加 `--stat`；可选 `guard_diff_hook.py` 见 `fl-ai-universal/scripts/README.md` |
| **改完代码或文档做静态自检** | `python -B -X utf8 scripts/agent_guard.py --mode diff` | SQL 禁 `DROP TABLE`、注释卫生、受保护文件、UTF-8、单测卫生、`.ai-scratch/` 等杂文件与 30 秒契约卡全由脚本拦截 |
| **接入企业业务仓行为宪法** | 复制 [templates/AGENTS.md](templates/AGENTS.md) 到目标业务仓根目录 | 2 KB 内极简业务模板，含只读查库、临时文件边界、契约卡与热冷文档入口；切勿复制本仓根目录自用 [AGENTS.md](AGENTS.md) |
| **复杂需求开启多模型联调** | 通用主规范见 `fl-ai-universal/multi-agent.md`，业务补充见 [common/需求开发通用流程.md](common/需求开发通用流程.md) 第五章 | 主流程与 `handoff.py` 归通用仓单点维护；业务仓仅叠加查库脱敏、文档域隔离与兄弟单测等 4 条增量 |
| **建需求库 / 交测自检 / 备发版** | 按需点读 [common/需求开发通用流程.md](common/需求开发通用流程.md)、[common/代码自检与上线前核查清单.md](common/代码自检与上线前核查清单.md)、[release/上线前发布批次规范.md](release/上线前发布批次规范.md) | 热区仅读台账与当前 `01`，其余全放冷区按需查阅 |

---

## 设计原则与消融实证

核心思路与姐妹仓 `fl-ai-universal` 一致：**能用脚本约束的，就不写进文档。** 在 4,700+ 源码文件的真实 Java 仓上完成 **18 组盲法消融评估**（详见 [CHANGELOG.md](CHANGELOG.md)）：全量文档与 46 个技能（319 文件 / 1.37 MB）中 **99.69% 从未被打开**，导致输入 Token **+41%**、耗时 **+97%**、完成率仅 **16.7%**；改为「极简 `AGENTS.md` + 守卫脚本与单测入口」后，完成率升至 **100%**、中位耗时减半且零违规。

## 核心解决的 7 个痛点

| 痛点 | 本工作流的解法 |
| :--- | :--- |
| **1. 上下文爆炸与口径漂移** | **热冷分离 + 单点真相**：`需求台账.md` 唯一管进度与基线，`01-需求与设计.md` 原地覆盖，过程与历史沉入冷区按需读 |
| **2. 纯文档规矩拦不住违规** | **Rules-as-Code**：[scripts/agent_guard.py](scripts/agent_guard.py) 硬拦截 SQL/注释/受保护文件/编码/单测/死链/契约卡/杂文件等 10 类规则，并对坏配置、缺文件、坏 Git 仓直接报错不假绿 |
| **3. 改完代码漏同步文档** | **自动化 `Stop` 钩子**：[hooks/doc_sync_guard.py](hooks/doc_sync_guard.py)（Antigravity 协议）在修改源码或 `.sql` 未同步文档时收尾自动提醒 |
| **4. 顺风局盲区与隐蔽 Bug** | **对抗式自检门禁**：交测与发版前强制逐条过筛 [common/代码自检与上线前核查清单.md](common/代码自检与上线前核查清单.md) |
| **5. 单模型盲点与多模型扯皮** | **通用 `multi-agent.md` + `handoff.py` + 业务补充**：通用仓单点管四条评审原则、开工门禁与仓外交接，本仓仅叠加查库脱敏、文档域隔离与兄弟单测增量 |
| **6. 上线前文档杂乱难核对** | **扁平发布批次**：按 [release/上线前发布批次规范.md](release/上线前发布批次规范.md) 先过《上线前确认单》再生成固定结构发布包 |
| **7. AI 全包导致需求跑偏黑盒** | **开工 30 秒人话契约卡**：交互拍板前纯文本复述问题/目标/前提/不做范围（≤5 行）+ 表/枚举/流转/3 条底线，零类名、绝不自动弹窗，并由 `agent_guard.py` 静态校验 |

---

## 仓库目录结构与全流程

```text
fl-ai-business/
├── README.md                                  # 人类入口、按需导航与落地指南
├── AI_SETUP.md                                # 给 AI 执行的接入与无损升级手册
├── AGENTS.md                                  # 本仓自用维护规则，不分发
├── CHANGELOG.md                               # 版本演进与 v2.2 盲法消融数据
├── scripts/
│   ├── README.md                              # 10 类规则清单、命令行用法与存量基线配置
│   ├── agent_guard.py                         # 零依赖 Python 3 静态守卫
│   └── test_agent_guard.py                    # agent_guard.py 独立单元测试与模板预算测试
├── hooks/
│   ├── README.md                              # Antigravity Stop 钩子接入、共存与卸载说明
│   ├── hooks.json                             # Antigravity 钩子配置模板
│   ├── doc_sync_guard.py                      # 文档同步门禁脚本（覆盖源码与 .sql DDL）
│   └── test_doc_sync_guard.py                 # doc_sync_guard.py 单元测试
├── common/                                    # 公共底座规范与模板（复制到 <docs-root>/common/）
├── templates/
│   ├── AGENTS.md                              # 分发模板：放入业务仓根目录的 2 KB 极简宪法
│   └── requirement/                           # 单需求四件套模板（01～04 + materials/原始需求与原话.md）
└── release/上线前发布批次规范.md              # 生产发布批次基石规范
```

```text
[0. 建底座]  文档库放 common/；业务仓放 templates/AGENTS.md + scripts/agent_guard.py + .agents/hooks/doc_sync_guard.py
     ▼
[1. 接需求]  复制 templates/requirement/ 新建 <日期>-<简称>/，原话锁进 materials/原始需求与原话.md
     ▼
[2. 设与审]  写 01 顶部 30 秒契约卡；复杂需求按 fl-ai-universal/multi-agent.md + 业务补充跑主写方 ↔ 复审方评审
     ▼
[3. 编与测]  编码落地 → agent_guard.py --mode diff + 离线单测 → 独立复审 → 对抗自检（Stop 钩子兜底文档同步）
     ▼
[4. 备上线]  按 上线前发布批次规范.md 先出《上线前确认单》→ 人工确认后生成扁平发布包 → 上线后封存回写台账
```

---

## 5 分钟在新项目落地

也可直接让 AI 按 [AI_SETUP.md](AI_SETUP.md) 自动接入或安全升级。

### 第 1 步 · 建独立文档库（避免过程文档污染代码 Git）
- 复制 `common/` 到 `<docs-root>/common/`，将 `*.template.md` 去掉 `.template` 后按项目填充；
- 复制 `release/上线前发布批次规范.md` 到 `<docs-root>/发布批次/`（多模型主规范直接复用 `fl-ai-universal/multi-agent.md`，无需在文档库维护副本）；
- 新建 `<docs-root>/需求记录/` 与 `<docs-root>/过旧文档梳理（永久不读）/`，每次接新需求复制 `templates/requirement/`。

### 第 2 步 · 业务代码仓放入宪法、守卫与钩子
- 复制 [templates/AGENTS.md](templates/AGENTS.md) 到业务仓根目录为 `AGENTS.md`（勿复制本仓根目录自用版），替换 `<docs-root>`、`<fl-ai-universal>` 与离线单测命令；若客户端不原生读 `AGENTS.md`，加一行薄引用指向 `AGENTS.md`；
- 复制 `scripts/agent_guard.py` 与 `scripts/test_agent_guard.py` 到业务仓 `scripts/`；存量项目按 [scripts/README.md](scripts/README.md) 配置 `<your-repo>/.agents/agent_guard.json` 基线白名单；
- 若使用 Antigravity，按 [hooks/README.md](hooks/README.md) 配置 `<your-repo>/.agents/hooks.json` 与 `<your-repo>/.agents/hooks/doc_sync_guard.py`。

### 第 3 步 · 日常节奏与必跑命令
- **开工**：只读 `<docs-root>/common/需求台账.md` + 当前需求的 `01-需求与设计.md`；改完必跑守卫与单测（macOS / Linux 替换 `python` 为 `python3`）：

```bash
python -B -X utf8 scripts/agent_guard.py --mode diff
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py" -v
```

> 维护 `fl-ai-business` 本仓时，再额外执行 `python -B -X utf8 -m unittest discover -s hooks -p "test_*.py" -v` 与 `python -B -X utf8 scripts/agent_guard.py --mode all`。

### 与 `fl-ai-universal` 配合及老项目安全升级
- **双仓分工不重复**：已安装 `fl-ai-universal --global` 的用户，业务项目直接使用本仓 [templates/AGENTS.md](templates/AGENTS.md)（通用全局规则已约定“项目规则优先”），**切勿对已有业务版 `AGENTS.md` 再跑 `fl-ai-universal/scripts/setup_project.py --target` 重复追加通用底线**（通用仓项目模式已输出 `[GLOBAL-OVERLAP]` 提示，且其 `--update` 指纹更新不会覆写未托管的业务版 `AGENTS.md`）。
- **老项目安全升级与卸载**：已有业务项目按 [AI_SETUP.md](AI_SETUP.md) 增量合并升级，保留项目定制条款与业务文档；企业规则**仅项目级生效、不做全局安装**；`fl-ai-universal` 的 `setup_project.py --remove-global` **不会清理手工注册的 Hook**（卸载前请分别按 [hooks/README.md](hooks/README.md) 与 `fl-ai-universal/scripts/README.md` 解绑）。

---

## 版本演进与许可

- **当前版本 `v2.10`**：对齐 `fl-ai-universal` 最新工程体系——拆分根 `AGENTS.md` 与 2 KB 分发模板 `templates/AGENTS.md`（附字节预算单测）、新增轻量 `AI_SETUP.md`、精简移除无脚本兜底的“考我两题”话术，并集中修复 `agent_guard.py` 与 `doc_sync_guard.py` 的多项实查盲区。完整演进记录见 [CHANGELOG.md](CHANGELOG.md)。
- **License**：[MIT](LICENSE) © Krwaby123
