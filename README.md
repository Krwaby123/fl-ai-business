# fl-ai-business

给企业后端、数据库和多需求发版用的 AI 协作流程。**照常打开代码仓，项目规则放在独立文档库，静态守卫从工具仓运行。新接入不在代码仓里放任何文件。**

## 第一次使用

把这句话发给能访问本地文件的 AI。

> 请拉取 https://github.com/Krwaby123/fl-ai-business，先读 AI_SETUP.md，再帮我接入当前业务项目。

AI 会确认文档放在哪里，准备工具和项目规则。缺少 [fl-ai-universal](https://github.com/Krwaby123/fl-ai-universal) 时会先说明再下载，用它查看代码差异和做多模型协作，无需全局安装。

- **愿意让 AI 记住项目**，先看它展示的文件位置和入口原文。同意后只在个人 AI 规则中加一句。以后在代码仓直接提需求，首次回复应说明已读项目规则。没看到这句就补发入口。
- **不改个人配置**，保存 AI 给你的那句话，每次开工发给它。团队共用一份 `<docs-root>/AGENTS.md`，每个人用自己的路径。
- **只想先试用**，文档库只需这一份规则。要管理需求时再加 `common/`、需求记录和发布批次。收尾核对设计、变更记录和台账，默认不装 Stop 提醒。

仓外读取可能需要授权。对 Claude Code 的命令建议只允许本次，避免持久授权在代码仓落文件。换电脑、删除入口或升级见 [接入手册](AI_SETUP.md)。**老项目可沿用仓内规则、守卫、白名单和 Hook，不自动迁移。**

> 执行接入或升级的 AI 必须先读 [AI_SETUP.md](AI_SETUP.md)。普通开发按项目规则开工，仅按需查下表。

## 日常开发

`<fl-ai-business>` 和 `<fl-ai-universal>` 分别代表两个工具仓的本机目录。以下命令在**本次代码工作树根目录**执行。若从别处运行，`--repo` 填实际工作树根目录，不能填子目录或照抄入口中的主仓路径。macOS / Linux 无 `python` 时用 `python3`。

| 场景 | 操作 |
| --- | --- |
| 看改动 | `python -X utf8 "<fl-ai-universal>/scripts/safe_diff.py" --repo .`，只看范围加 `--stat` |
| 改完自检 | `python -B -X utf8 "<fl-ai-business>/scripts/agent_guard.py" --repo . --mode diff`，有定制按 [守卫说明](scripts/README.md) 加 `--config`。在同一工作树按项目规则跑离线单测 |
| 新建需求与交测 | 从 `templates/requirement/` 建需求目录，按 [通用流程](common/需求开发通用流程.md) 更新文档，单独检查外置 01，交测前过 [核查清单](common/代码自检与上线前核查清单.md) |
| 多模型联调 | `<fl-ai-universal>/multi-agent.md` 和通用流程第五章 |
| 备发版 | 按 [发布规范](release/上线前发布批次规范.md) 核对生产到发包版本的净变化，单独检查最终交付 SQL |

---

## 设计原则与消融实证

核心思路与姐妹仓 `fl-ai-universal` 一致：**能用脚本约束的，就不写进文档。** 在 4,700+ 源码文件的真实 Java 仓上完成 **18 组盲法消融评估**（详见 [CHANGELOG.md](CHANGELOG.md)）：全量文档与 46 个技能（319 文件 / 1.37 MB）中 **99.69% 从未被打开**，导致输入 Token **+41%**、耗时 **+97%**、完成率仅 **16.7%**；改为「极简 `AGENTS.md` + 守卫脚本与单测入口」后，完成率升至 **100%**、中位耗时减半且零违规。

## 核心解决的 7 个痛点

| 痛点 | 本工作流的解法 |
| :--- | :--- |
| **1. 上下文爆炸与口径漂移** | **热冷分离 + 单点真相**：`需求台账.md` 唯一管进度与基线，`01-需求与设计.md` 原地覆盖，过程与历史沉入冷区按需读 |
| **2. 纯文档规矩拦不住违规** | [静态守卫](scripts/README.md) 检查 SQL、注释、受保护文件、编码、单测、死链、契约卡和杂文件，并区分错误与人工复核提醒 |
| **3. 改完代码漏同步文档** | 收尾逐项核实文档归属，只更新变化的事实。旧项目可沿用 [Antigravity Stop 钩子](hooks/README.md) |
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
│   ├── README.md                              # 规则清单、命令行用法与存量基线配置
│   ├── agent_guard.py                         # 零依赖 Python 3 静态守卫
│   └── test_agent_guard.py                    # agent_guard.py 独立单元测试与模板预算测试
├── hooks/
│   ├── README.md                              # Antigravity Stop 钩子接入、共存与卸载说明
│   ├── hooks.json                             # Antigravity 钩子配置模板
│   ├── doc_sync_guard.py                      # 文档复核提醒脚本（覆盖源码与 .sql DDL）
│   └── test_doc_sync_guard.py                 # doc_sync_guard.py 单元测试
├── common/                                    # 公共底座规范与模板（复制到 <docs-root>/common/）
├── templates/
│   ├── AGENTS.md                              # 分发模板：放入文档库根目录的项目规则（≤ 2 KB）
│   └── requirement/                           # 单需求四件套模板（01～04 + materials/原始需求与原话.md）
└── release/上线前发布批次规范.md              # 生产发布批次基石规范
```

```text
[0. 建底座]  文档库放 AGENTS.md，完整项目再加 common/、需求记录/ 和发布批次/
     ▼
[1. 接需求]  复制 templates/requirement/ 新建 <日期>-<简称>/，原话锁进 materials/原始需求与原话.md
     ▼
[2. 设与审]  写 01 顶部 30 秒契约卡；复杂需求按 fl-ai-universal/multi-agent.md + 业务补充跑主写方 ↔ 复审方评审
     ▼
[3. 编与测]  编码落地 → 工具仓守卫检查本地改动 + 项目离线单测 → 独立复审 → 对抗自检 → 核对文档
     ▼
[4. 备上线]  按 上线前发布批次规范.md 先出《上线前确认单》→ 人工确认后生成扁平发布包 → 上线后封存回写台账
```

---

## 版本演进与许可

- 已发布版本与本轮未发布变更见 [CHANGELOG.md](CHANGELOG.md)。
- **License**：[MIT](LICENSE) © Krwaby123
