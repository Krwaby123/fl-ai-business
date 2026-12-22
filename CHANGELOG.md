# 变更记录（CHANGELOG）

本文件按时间倒序记录 `fl-ai-business` 的架构演进、设计取舍与实证依据。

---

## 未发布

- 增加按项目添加、预览和卸载个人入口的命令。只移除已确认且内容未改的托管行，保留手写规则、其他项目、仓外文档及旧版仓内文件。

- 新接入只在独立文档库放一份项目规则。个人入口先预览、同意后才添加，也可每次开工口述。代码仓不放副本，默认不装 Stop，老项目不自动迁移。
- 守卫从工具仓对实际代码工作树运行。可用 `--config` 单独指定配置，缺失、损坏或根节点不是对象均报错，包括 `--files`。省略时保留原行为。

- 日常按任务读取文档，暂定实现和上线回执沿用更新矩阵，分开记录版本行为、业务确认、冒烟结果与观察日期。
- 发布前核对生产与发包版本的净变化和热修，生成后复核最终 SQL，区分批次状态与需求状态。
- 守卫识别跨行 DDL，普通 UPDATE / DELETE 缺少外层 WHERE 时告警。Stop 按各需求的改动时间提醒，归属须复核。
- 升级时核实官方旧版并保护项目自改，增加模板改名和发布规范部署后的链接测试。

## [v2.10] - 2026-12-22

### 架构对齐通用仓 + 规则瘦身 + `agent_guard.py` / `doc_sync_guard.py` 盲区加固

#### 动机
姐妹仓 `fl-ai-universal` 近期陆续完成了根 `AGENTS.md` 与 `templates/AGENTS.md` 分离、字节预算单测、临时文件 `ai-scratch`/`.ai-scratch/` 规范、`AI_SETUP.md` 与无损 `--update`、以及 `multi-agent.md` / `handoff.py` 精简；企业仓需同步这些工程成果，同时修复实查发现的 `agent_guard.py` 与 `doc_sync_guard.py` 多项静默漏检/假绿盲区。

#### 变更清单
- **拆分本仓自用与业务分发模板（`AGENTS.md`、新增 `templates/AGENTS.md`）**：
  - 根目录 `AGENTS.md` 改为 `fl-ai-business` 自身维护规则（1.1 KB），明确全量测试与模板检查纪律；
  - 业务项目分发模板迁至 `templates/AGENTS.md`，对齐通用仓补齐临时文件 `ai-scratch`/`.ai-scratch/`、`git status --short`、不可逆/共享线上配置确认、`--stat` 与禁裸跑全量 `git diff`、按需读 `multi-agent.md`，并移除无脚本/无模板兜底的“考我两题”与速记卡话术，体积从 **3,249 B 压至 1,999 B（-38.5%）**；
  - `scripts/test_agent_guard.py` 新增 `BusinessTemplateBudgetTest`（卡 2,048 B 字节预算、必含红线关键字与模拟部署态 `doc-links` 零死链；在部署到业务仓不含 `templates/AGENTS.md` 时自动跳过）。
- **新增轻量 AI 接入与无损升级手册（`AI_SETUP.md`、`README.md`、`common/需求开发通用流程.md`）**：
  - 新增 `AI_SETUP.md` 并于 `README.md` 顶部提供 AI 直通入口（干净 `git pull --ff-only`、只读盘点、先确认再增量合并、绝对不覆写项目定制与业务文档）；
  - 对齐通用仓最新特性与术语（`--update` 指纹更新、`[GLOBAL-OVERLAP]`、主写方/复审方、`<docs-root>` 正式文档域与 `<handoff-dir>` 仓外交接域隔离），修正 `README.md` 引用不存在的 `v3.0` 方向描述。
- **`scripts/agent_guard.py` 5 项盲区修复与单测扩充（15 → 22 项）**：
  - `stray-temp-files` 新增目录段检测，拦截 `.ai-scratch/` 及 `tmp/`、`temp/`、`scratch*/` 内残留文件（支持 `stray_temp_dir_patterns` 配置）；
  - `--files` 遇到不存在路径改为直接报 `input-path` ERROR（不依赖 Git 仓，消灭静默假绿并删掉流程与脚本文档中的补丁提醒）；
  - `run_git_checked` 不再静默吞错：兼容无首提交新仓（unborn `HEAD`），非 Git 或损坏 `.git` 仓在 `--mode diff`/`--mode all` 下报 `git-status` ERROR；
  - `--mode diff` 补齐已暂存新业务类的 `new-class-has-test` 校验、改动根文档时的 `doc-links` 校验与 `.py`/`.ts`/`.js` 扩展；修复 `.py` 字符串内 `//` 误报 `comment-hygiene`；
  - `.agents/agent_guard.json` 损坏时直接报 `config` ERROR；SQL 剥离器补齐 MySQL `\'` 转义与 `#` 行注释；清理 `known_roots` 残留旧目录。
- **`hooks/doc_sync_guard.py` 实用盲区加固（`hooks/README.md`、单测 4 → 6 项）**：
  - 默认覆盖仓库根目录与子目录 `.sql` DDL 改动（`ddl_extensions`，自动排除 `src/test/` 与 `.ai-scratch/`）；
  - 支持通过 `.agents/doc_sync_guard.json` 配置 `extra_ignored_patterns` / `ignored_path_patterns` 适配非 Java 业务仓；坏 JSON 配置输出诊断警告至 `stderr` 并保持 fail-open；加固 `find_repo_root` 向上寻根逻辑。

---

## [v2.9] - 2026-12-14

### 架构解耦：移除业务仓独立 `multi-agent/` 重复副本，多模型主规范统一归 `fl-ai-universal` 单点维护

#### 动机
此前业务仓独立维护 `multi-agent/多模型协同评审与编码提示词规范.md`（~15 KB），其中 80% 以上内容与姐妹仓 `fl-ai-universal/multi-agent.md` 重复，每次迭代通用联调流程（如双模型直落、三态放行、两问 ROI）都必须双仓同步改稿，徒增维护耦合与口径漂移风险。

#### 变更清单
- **删除 `multi-agent/多模型协同评审与编码提示词规范.md`**：多模型通用角色、三态放行、两问防无底洞、双模型直落、`S1`–`S5` 状态机与接力模板统一由 `fl-ai-universal/multi-agent.md` 单点维护（与 `safe_diff.py` 单点原则一致）。
- **`common/需求开发通用流程.md`**：末尾新增 4 条极简「五、多模型协同业务补充」（查库与脱敏、项目文档独占、生产反常识数据与口头裁剪写死、业务 `S4a` 全量兄弟单测 + `agent_guard` + 对抗自检），零复述通用流程。
- **`README.md`**：更新按需导航、目录树、落地步骤与当前版本说明，去除业务仓独立多模型规范引用。

---

## [v2.8] - 2026-12-14

### 核心同步与缺陷修复：对齐通用仓 Gate 1 / 双仓接入体验 + 4 项实战缺陷修复与只读 Git 加固

#### 动机
随着通用姐妹仓 `fl-ai-universal` 升级 `--global`/`--remove-global`、`AI_SETUP.md`、Gate 1 自己话复述与跨客户端裸 `git diff` 拦截 Hook（`guard_diff_hook.py`），业务仓需消除双仓配合时的重复接入缺口与文档漂移，同时修复红队实测发现的 4 个真实落地缺陷。

#### 变更清单
- **Gate 1 契约卡升级与模板缺陷修复（`templates/requirement/01-需求与设计.md`、`AGENTS.md`、`common/需求开发通用流程.md`）**：
  - 将 `01-需求与设计.md` 父标题由 `## 零、30秒人话契约卡与硬边界` 改为 `## 零、需求概览与硬边界`，修复 `agent_guard.py` 匹配父标题导致 `0.2` 混入契约卡行数与类名扫描的缺陷（无需改动现有守卫算法，兼容存量文档）；
  - `0.1 30秒人话契约卡` 首项新增「目标、问题与不做边界（用自己的话复述，≤5 行）」，保留表/枚举/流转/3 条底线为企业需求标准项（零散小补丁不建需求目录可跳过）；
  - 清除 `AGENTS.md:4` 对 `hooks/doc_sync_guard.py` 的反引号路径引用，消除部署到目标业务仓后 `check_doc_links` 误报死链；精简 `AGENTS.md` 措辞避免净膨胀；流程与脚本文档补齐外置 `<docs-root>` `01` 文件的 `--files` 按需校验命令与存在性提醒。
- **Hook 加固与协议边界明确（`hooks/hooks.json`、`hooks/doc_sync_guard.py`、`hooks/README.md`、新增 `hooks/test_doc_sync_guard.py`）**：
  - `hooks/hooks.json` 保留 Antigravity 相对启动路径并加 `-B`；`hooks/README.md` 明确仅适配 Antigravity `Stop` 协议、启动目录规则、与通用仓 `"guard-raw-diff"` 同级键共存、fail-open 语义与手动卸载步骤；
  - `hooks/doc_sync_guard.py` 补齐 `--untracked-files=all` 与只读 Git 参数，修复新建未跟踪业务目录折叠漏检；新增独立单元测试 `hooks/test_doc_sync_guard.py`（含真实临时 Git 仓端到端验证）。
- **静态守卫只读 Git 加固与独立单测（`scripts/agent_guard.py`、`scripts/test_agent_guard.py`、`scripts/README.md`）**：
  - `run_git` 统一加 `--no-optional-locks -c core.quotepath=false -c diff.autoRefreshIndex=false -c core.fsmonitor=false`，`diff` 调用补 `--no-ext-diff --no-textconv`；文档与测试命令统一使用 `python -B -X utf8`；
  - `scripts/test_agent_guard.py` 新增契约卡边界、Git 只读参数与部署态 `doc-links` 三组独立单测（零依赖工具仓独有目录）。
- **`README.md` 轻量瘦身（`A1`）与多模型规范轻补丁（`B1`）**：
  - `README.md` 压简重复章节与旧路线图、删除易漂移精确字节数、统一 Hook 部署路径，新增「与 `fl-ai-universal` 配合及老项目安全升级」指南（明确 `--skip-agents --with-human-sync` 单装技能与 `--remove-global` 不清手工 Hook）；
  - `multi-agent/多模型协同评审与编码提示词规范.md` 头部补注单工具子代理可直接复用第三章评审原则，模板 2 补充禁止裸跑全量 `git diff`，并新增双模型模式收到 `✅ 同意放行` 且无写库/高危变更时同轮直接落地进入 `S4a`（免吐中间 `S3` 施工单）的省 Token 直通规则；修正本文件开篇历史旧仓名。

---

## [v2.7] - 2026-12-10

### 核心同步：非阻断人脑沉淀门禁对齐 + `S4b` 证据范围与 `fl-ai-universal` 口径同步

#### 动机
随着通用姐妹仓 `fl-ai-universal` 将 `human-sync-gate` 升级为严格可选、永不自动弹窗阻断挂机的非阻断模式，同时为 `safe_diff.py` 补强严格只读（`-c diff.autoRefreshIndex=false`）、UTF-8 字节硬封顶与非 Git 元数据降级，业务仓需同步消除旧版“封单自动弹窗”对无人值守任务的阻塞风险，并保持双仓多模型复审口径一致。

#### 变更清单
- **`AGENTS.md` & `common/需求开发通用流程.md`**：取消交测/封单前“直接自动弹出 2 道选择题”的强制弹窗规则，明确**编码、跑测、封单与持续性/无人值守任务严禁自动弹窗阻断**；保留开工「30秒人话契约卡」（`agent_guard.py` 静态校验不变），将 15 秒防炸复习题改为由负责人主动发起触发。
- **`multi-agent/多模型协同评审与编码提示词规范.md`**：模板 2 同步补齐 `S4b` 复审 `safe_diff.py` 证据范围要求（核对首行 `Mode=GIT`、`Scan=COMPLETE` 及省略/`[OUTPUT CAPPED]` 项）与带空格路径双引号写法。
- **`README.md` & `scripts/README.md`**：同步非阻断人脑沉淀说明、`fl-ai-universal` 姐妹仓最新能力简介与 `safe_diff.py` 调用口径。

---

## [v2.6] - 2026-12-09

### 核心升级：防“无底洞边界”三项手术级补丁 + 业务版协同规范去重瘦身（`multi-agent v2.4`）

#### 实战复盘动机
实战仅投喂单份 `multi-agent.md` 时发现：审核模型（GPT）仍会因缺少免责中间态而拿极低概率边界卡死“暂不放行”，复审在旧会话里容易持续执念同一边界；主控模型（Gemini）只有在被人工追问时才切换出“现实 ROI / 防无底洞”视角。同时实测业务版协同规范经多轮叠代已膨胀至 `28.5 KB / 260 行`，多处跨章重复复述。

#### 变更与实测瘦身效果
- **三项轻量补丁（双仓同步合入 `fl-ai-universal/multi-agent.md` 与本仓 `multi-agent/多模型协同评审与编码提示词规范.md` `v2.4`）**：
  1. 审核首行改三态表态：`✅ 同意放行` / **`🟡 带已知边界放行（无主流程真漏洞，仅剩低概率边界由负责人拍板留二期）`** / `🔴 暂不放行`，既不钝化防御锐度，又消除为免责硬卡上线；
  2. 主控核验固化为中立两问：**① 技术事实（`路径:行号`）+ ② 现实 ROI（是否易触发、修它是否掉进“补一引三”无底洞）**；
  3. `S4b` 复审模板固定置顶 `【负责人已拍板豁免项（本期明确不修，复审严禁再以本条拒放行）】`，且围绕同一边界吵僵 ≥2 轮直接换新审核会话切断执念锁死。
- **实测体量对比**：
  - 通用仓 `fl-ai-universal/multi-agent.md`：`95 行 / 10,108 B` → **`93 行 / 10,160 B`**（仅 `+52 B` / `+0.5%`，近乎零增量）；
  - 本仓 `multi-agent/多模型协同评审与编码提示词规范.md`：`260 行 / 28,490 B` → **`122 行 / 14,167 B`**（在完整保留全部查库/文档/单测红线与 4 套模板前提下净减 **50.3%**）。

---

## [v2.5] - 2026-12-08

### 核心升级：多模型轻量性格对冲（`multi-agent v2.3`）+ 仓库临时杂文件硬拦截

#### 背景与设计克制
针对三家模型实战中的典型偏置（GPT 防御强但易拿低概率边界卡发版、Gemini 易先夸后盲从跳过核验、DeepSeek 易在仓库乱留临时文件且遇坑闷头硬改），采用**不钝化优势、不增冗余回合**的极轻调整：

#### 变更清单
- **`multi-agent/多模型协同评审与编码提示词规范.md`（升级至 `v2.3`，同步更新通用仓 `fl-ai-universal/multi-agent.md`）**：
  - **审核端（GPT）**：保留全部红队锐度，仅要求将问题分为「主流程真漏洞」与「低概率边界（供负责人定夺本期修或留二期）」；
  - **主控端（Gemini）**：禁开场吹捧、先查真实源码再表态（真对即痛快采纳不硬杠）；仍在联调或有重大取舍时只出联调/请示（不写废稿）；终案已放行且 100% 核验通过时，**同轮直接按两段式输出「顶部 3～5 行核验结论 + 分隔线 + 完整 `S3` 施工单」**，省去 1 整轮长上下文输入 Token，同时把开工扳机保留在负责人手中（可复制给 DeepSeek/新开执行会话，或直接授权主控执行）；
  - **编码端（DeepSeek 等）**：内嵌临时脚本放系统临时目录纪律与「规格冲突 / 需改清单外文件 / 同错连修 2 次未过」强制停手回报线。
- **`scripts/agent_guard.py` & `scripts/test_agent_guard.py`**：新增第 10 类静态守卫 `stray-temp-files`，拦截未跟踪残留的 `tmp*`/`temp*`/`debug*`/`scratch*`/`*.bak`/`*.orig` 杂文件且不误伤 `templates/`、`Template*.java`、`DebugController.java` 等合法路径，单测增至 12 项。
- **`scripts/README.md` & `README.md`**：同步 10 类守卫清单与 `multi-agent v2.3` 摘要。

---

## [v2.4] - 2026-12-08

### 核心升级：双路口零意志力人脑沉淀门禁（防“AI 全包实现、人对业务一知半解”）

#### 背景与动机
AI 全面接管前后端与运维编码后，工程师很容易丧失手写代码时的认知摩擦；而依赖“事后看长文档/代码导读”或“上线稳住后自觉补课”反人性、必拖延烂尾。本版本将 Rules-as-Code 思路延伸到**人脑认知同步**：取消独立学习作业，把沉淀寄生在「开工签字」与「封单交测」两个必经路口，并将打字复盘降维成 15 秒一键点选。

#### 变更清单
- **`templates/requirement/01-需求与设计.md`**：顶部新增 `### 0.1 30秒人话契约卡`（核心表与中文枚举、对象一生流转、3 条业务底线，限 30 行内、零代码类名），把“给人拍板的骨架”与“给 AI 编码的密文”物理拆开。
- **`scripts/agent_guard.py` & `scripts/test_agent_guard.py`**：新增第 9 类静态守卫 `contract-card`（检查 `01-需求与设计.md` 必须包含契约卡、非空行数 ≤ `contract_card_max_lines`（默认 35）、禁止泄漏 `ServiceImpl`/`Mapper.xml`/`TransactionTemplate` 等实现类名，支持 `.agents/agent_guard.json` 存量白名单棘轮），新增 2 项单元测试（总计 11 项），并对跨模式 findings 去重。
- **`AGENTS.md` & `common/需求开发通用流程.md`**：将「开工前契约拍板点选」与「封单前 2 题一键点选防炸抽查 + 自动刷新业务速记/枚举速查卡」焊进必经流程，配合 `fl-ai-universal` 的 `human-sync-gate` 全局 Skill 联动生效。
- **`scripts/README.md` & `README.md`**：同步规则清单（8 → 9 项）与第 7 项核心痛点说明。

---

## [v2.3] - 2026-12-08

### 核心升级：物理双仓拆分（`fl-ai-universal` 全领域通用仓 + `fl-ai-business` 企业业务研发仓）

#### 背景与动机
实战中进一步发现：**“全领域通用能力”与“企业后端业务流程”必须物理分仓**。在做游戏开发、独立工具或空项目时，数据库只读、需求四件套、发版批次规范与 Java 守卫全都是多余上下文；同时跨仓同步多模型改动现状时，需要一个不依赖任何业务文档、不触碰暂存区且带物理字节上限的只读 diff 工具。

#### 拆分与变更
- **拆出独立全领域通用仓 `fl-ai-universal`**：集中存放纯通用极简 `AGENTS.md`、去业务化的通用多模型联调规范 `multi-agent.md` 与零依赖只读上下文预算守卫 `scripts/safe_diff.py`（及 12 项真实临时 Git 仓单测 `scripts/test_safe_diff.py`），本仓不再保存重复副本。
- **本仓定位明确为企业业务研发工作流仓 `fl-ai-business`**：
  - **`README.md`**：写入仓库初衷与双仓物理拆分脉络，新增「AI 拉取本仓后的 30 秒按需导航」（严禁一次性通读全仓文档）并指向姐妹仓 `fl-ai-universal`；
  - **`AGENTS.md`**：明确为企业业务项目极简根模板，补入 `<fl-ai-universal>/scripts/safe_diff.py` 预算看改动命令入口；
  - **`scripts/README.md`**：聚焦 `agent_guard.py` 8 类业务静态守卫，标明跨仓预算 diff 直接调用 `fl-ai-universal`；
  - **`multi-agent/多模型协同评审与编码提示词规范.md`（升级至 `v2.2`）**：明确为企业业务研发版，并新增「负责人提前拍板跳过 `S2` 尾轮直通执行」低耗同步分支规则。

---

## [v2.2] - 2026-12-08

### 核心转变：从“纯文档叮嘱 AI 自觉”升级为“规则代码化（Rules-as-Code）+ 极简 `AGENTS.md`”

#### 背景与实证依据
此前习惯将大量编码规范、SQL 红线、注释要求、架构说明及多平台通用 skills（Trellis/GitNexus 等）以 Markdown 文本堆入业务仓库，期望 AI 阅读后自觉遵守。但在真实大型 Java 业务仓库（4,700+ 源码文件）开展 **3 条件 × 2 个代表性真实任务 × 3 次全新隔离复现（共 18 次独立运行）的盲法消融评估**（独立跨家族模型评判盲化 diff + 10 项隐藏探针与压力测试 + 对话流防泄露审计）后，得到以下实证结果：

| 对照条件 | 文本规模 | 总分中位数 (/100) | 240s 内完整收尾率 | 中位输入 Token | 中位耗时 | 额外文档打开情况 |
|---|---|---:|---:|---:|---:|---|
| **A：全量现行文档 + 46 个 skills** | 319 文件 / 1.37 MB | 95.75 | **1/6 (16.7%)** | 77,039 (+41.0%) | 247.4s (+97.4%) | **317/318 从未打开 (0/6)** |
| **B：精简根目录 + 2.2 KB 领域文档** | 2 文件 / 3.4 KB | 96.25 | 6/6 (100%) | 56,257 (+3.0%) | 161.1s (+28.6%) | 领域文档打开 5/6 |
| **C：仅极简根目录 `AGENTS.md`（0 skills）** | 1 文件 / ~1.0 KB | **96.00** | **6/6 (100%)** | **54,622（基线）** | **125.3s（基线）** | 无额外文档 |

关键发现：
1. **纯文档规则会静默失效**：审计中发现仓库已有建表脚本仍遗留可执行 `DROP TABLE IF EXISTS`，证明只写在 `AGENTS.md` 里无法替代程序检查。
2. **未打开的 skills 与过期说明会造成净损害**：99.69% 的框架技能/重复副本从未被打开，却持续占用上下文窗口（+41% 输入 Token），且过期构建命令将 6/6 的 A 组复现引入慢构建超时陷阱（5/6 超时，1 次甚至在写完单测前超时）。
3. **高杠杆文本只有两类**：一是程序无法判定的外部操作红线与文档路径指针，二是直接可执行的本地校验/单测命令入口（仅 2 行命令就让完成率从 16.7% 升至 100%、耗时减半）。

#### 新增
- **`scripts/agent_guard.py`**（零三方依赖 Python 3 守卫 CLI）：将 8 类可机械检查规则代码化并支持 `--mode diff` / `--mode all` / `--files` / `--json` 以及 `.agents/agent_guard.json` 存量基线棘轮配置：
  - `sql-ddl`：剥离注释与字符串字面量后拦截可执行 `DROP TABLE` / `TRUNCATE`、无 `IF NOT EXISTS` 的建表及缺少 `PRIMARY KEY` 的新表；
  - `comment-hygiene`：拦截新增注释中的自解释套话（「冗余」「便于排查」「与现有风格一致」）、内部需求编号及 `（TABLE.COL）` 括注；
  - `protected-files`：拦截暂存区中的本机启动/构建/配置文件；
  - `encoding-mojibake`：拦截非 UTF-8 编码与新增 `\uFFFD` 乱码替换符；
  - `test-hygiene`：将消融中高频出现的单测墙钟耗时断言（`System.nanoTime`/`currentTimeMillis` + `assert*`）固化为 `ERROR`，对 `ReflectionTestUtils.setField` 给出 `WARN`；
  - `numeric-precision`：拦截 `new BigDecimal(double 字面量)` 精度构造陷阱；
  - `new-class-has-test`：要求新增核心业务类同步配套 `*Test.java`；
  - `doc-links`：校验根目录文档中的反引号仓库路径引用，拦截死链与文档腐烂。
- **`scripts/test_agent_guard.py`**：为上述守卫规则提供 9 项 `unittest` 自动化单元测试。
- **`scripts/README.md`**：守卫规则对照表、命令行用法与存量项目基线接入指南。
- **`CHANGELOG.md`**：新增本变更记录文件。

#### 变更
- **`AGENTS.md`**：由 5,031 字节（45 行）精简至 ~1.4 KB（6 条核心条目）。移除已由 `scripts/agent_guard.py` 与 `hooks/doc_sync_guard.py` 强制执行的重复文字说明，保留不可简化的外部环境/人工审批红线、热冷文档指针与可执行校验/测试命令入口。
- **`README.md`**：新增痛点 #2（规则代码化 + 极简 `AGENTS.md`）、消融实证摘要、更新目录树、全流程生命周期图、5 分钟落地指南与 `v2.2` 演进路线图。

---

## [v2.1] - 2026-11（commit `3f9614c`）

- 升级 `multi-agent/多模型协同评审与编码提示词规范.md` 至 `v2.1`：新增双向联调沟通纪律、禁用外层整段代码块包裹联调正文以防压缩漏项、明确主控与审核双向独立判断（反盲从/反硬挑/分歧熔断）及同会话增量精简原则。

---

## [v1.0 / v2.0] - 2026-11（commit `6568fb2`）

- 初始化通用 AI 协作工作流第一批核心文档、需求四件套模板（`templates/requirement/`）、八项对抗式代码自检清单（`common/代码自检与上线前核查清单.md`）、上线前发布批次规范（`release/`）、多模型协同规范及 `Stop` 钩子文档同步门禁（`hooks/doc_sync_guard.py`）。
