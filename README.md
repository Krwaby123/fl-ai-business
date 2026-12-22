# fl-ai-business

> **让 AI 帮你接入、升级或安全卸载**：首次接入说「拉取 `https://github.com/Krwaby123/fl-ai-business`，帮我接入当前业务项目」；升级说「拉取最新版 `fl-ai-business`，帮我安全升级」；卸载当前项目直接说「帮我卸载这个项目的 `fl-ai-business`」（先预览再移除，只删本项目的托管入口，绝不动业务文档、其他项目和手写规则）。
> **给执行接入、升级或卸载的 AI**：必须先读取 [AI_SETUP.md](AI_SETUP.md)，严格按预览确认和保护定制红线执行；日常开发直接按项目规则开工，无需加载该文件。

面向企业后端、数据库与多需求长周期项目的 AI 研发工作流（日常小项目或脚本只用姐妹仓 [fl-ai-universal](https://github.com/Krwaby123/fl-ai-universal)）。

---

## 核心目标

1. **让 AI 持续、稳定地研发业务**：[需求台账](common/需求台账.template.md)单点管进度和版本，[单需求目录](templates/requirement/)按用途拆开文档，开工按需读取，跨会话顺畅接续且控住上下文与 Token。
2. **降低编码和上线的业务风险**：默认只读查库、禁跑副作用定时任务，改完跑 [scripts/agent_guard.py](scripts/agent_guard.py) 拦 SQL/单测/杂文件等错误，交测前过[核查清单](common/代码自检与上线前核查清单.md)，发版前对照生产与发包版本差异并复核最终 SQL。
3. **让人看得懂关键决定，事后有据可查**：动手前先交「30 秒人话契约卡」对齐目标与底线；分开记录「已上线 / 冒烟通过 / 业务已确认」；原始原话、现行设计、实跑证据与变更记录全程留档，便于追溯、复盘和后续文档编写。

---

## 核心模块

| 模块 | 作用 | 说明 |
| :--- | :--- | :--- |
| [templates/AGENTS.md](templates/AGENTS.md) | 业务项目极简规则模板（< 2 KB） | 放在仓外文档库，含只读查库、契约卡、热冷文档与命令入口；勿复制本仓根 [AGENTS.md](AGENTS.md) |
| [scripts/project_entry.py](scripts/project_entry.py) | 单个项目个人入口的预览、添加与安全卸载 | 带项目标识与内容指纹校验，只删未改动的本项目托管行；详见 [个人入口用法](scripts/README.md#个人入口) |
| [scripts/agent_guard.py](scripts/agent_guard.py) | 零依赖 Python 3 静态守卫 | 拦截跨行 `DROP TABLE`、`TRUNCATE`、无外层 `WHERE` 更新/删除、精度陷阱、漏单测、杂文件与契约卡违规 |
| [common/需求开发通用流程.md](common/需求开发通用流程.md) | 需求目录、更新时机与多模型业务补充 | 通用多模型规范归 [multi-agent.md](https://github.com/Krwaby123/fl-ai-universal/blob/main/multi-agent.md)，本仓只补查库脱敏、文档域隔离与兄弟单测 |
| [common/代码自检与上线前核查清单.md](common/代码自检与上线前核查清单.md) | 8 项对抗式自检清单 | 交测前、发版前与修完严重缺陷后逐条过筛 |
| [release/上线前发布批次规范.md](release/上线前发布批次规范.md) | 生产发布批次规范 | 先核对生产与发包版本净差异并过《上线前确认单》，再生成扁平发布包 |
| [hooks/doc_sync_guard.py](hooks/doc_sync_guard.py) | 可选 Antigravity `Stop` 提醒钩子 | 新项目默认不装，仅维护旧版仓内钩子时参考 [hooks/README.md](hooks/README.md) |

---

## 快速上手

新项目默认**零侵入**：业务代码仓 **0 新增文件**，规则和需求文档放仓外独立文档库，本机共用 `fl-ai-business` 与 `fl-ai-universal` 工具仓；新会话通过个人规则里的一句话托管入口（或每次开工顺口发一句）加载项目规则。旧版仓内项目原样继续用，不自动迁移。详见 [AI_SETUP.md](AI_SETUP.md)。

macOS / Linux 无 `python` 时改用 `python3`；日常命令先切到本次代码工作树根目录（`git rev-parse --show-toplevel`）再运行，完整参数见 [scripts/README.md](scripts/README.md)：

```bash
# 1. 只读看本地改动，封顶 12 KB（只看范围加 --stat）
python -X utf8 "<fl-ai-universal>/scripts/safe_diff.py" --repo .

# 2. 跑静态守卫（外置设计稿 / 交付 SQL 用 --files，定制配置加 --config）
python -B -X utf8 "<fl-ai-business>/scripts/agent_guard.py" --repo . --mode diff

# 3. 安全卸载单个项目的个人入口（先只读预览拿指纹，确认后追加 --apply <预览指纹> 执行）
#    --client 仅传本机在用客户端（codex / claude / gemini）；不删业务文档、手写规则、其他项目与旧版仓内文件
python -B -X utf8 "<fl-ai-business>/scripts/project_entry.py" remove --repo "<主仓根目录>" --client codex claude
python -B -X utf8 "<fl-ai-business>/scripts/project_entry.py" remove --repo "<主仓根目录>" --client codex claude --apply <预览指纹>
```

维护本仓时运行全量单元测试与守卫：

```bash
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s hooks -p "test_*.py" -v
python -B -X utf8 scripts/agent_guard.py --mode all
```

---

## 仓库结构

```text
fl-ai-business/
├── README.md                           # 快速入口与模块导航
├── AI_SETUP.md                         # 给 AI 执行的接入、升级与卸载手册
├── AGENTS.md                           # 本仓自用维护规则，不分发
├── CHANGELOG.md                        # 版本演进与消融实验记录
├── templates/
│   ├── AGENTS.md                       # 分发模板：业务项目极简规则
│   └── requirement/                    # 单需求四件套模板（01～04 + 原始原话）
├── common/                             # 通用流程、自检清单与台账/环境/决策模板
├── release/上线前发布批次规范.md        # 生产发布批次规范
├── scripts/                            # project_entry.py 个人入口管理、agent_guard.py 静态守卫与单测
└── hooks/                              # 可选 Antigravity Stop 钩子、单测与说明
```

---

## License

[MIT](LICENSE) © Krwaby123
