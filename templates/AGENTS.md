# AGENTS.md

> 企业业务模板，替换占位符使用（非业务用 `fl-ai-universal/templates/AGENTS.md`）。机械检查交 `scripts/agent_guard.py` 与同步钩子，此文件只留红线与入口。

1. **数据库与高危确认**：默认只读；DDL/DML 前列 SQL 与影响待确认，禁事务试跑 DDL，造数用 `_TEST` 表测完清。禁跑副作用定时任务；不可逆删除、改共享/线上配置、重启服务或动共享库前先确认。
2. **Git 与实跑举证**：不默认 `git commit`/`push`/切分支/`git add .`，只报改动清单；未实跑构建测试不宣称通过，结论附命令与输出。
3. **改动克制与临时文件**：不越界重构；改存量逻辑留注释回退，新码不留废注释。临时文件放会话临时目录或系统 `ai-scratch/<项目名>/`，沙箱受限时用 `.ai-scratch/`（不改 gitignore）；收尾只删自建项，禁整根或通配删，以 `git status --short` 验净。
4. **动手前契约拍板**：交互拍板前（小补丁可跳），纯文本写 `01-需求与设计.md` 顶部「30秒人话契约卡」（复述问题/目标/前提/不做范围 ≤5 行 + 表/枚举/流转/3 条底线，零类名、禁弹窗）；已授权不重复等。
5. **文档热冷入口**（无外置库可跳）：开工只读 `<docs-root>/common/需求台账.md` 与当前 `01-需求与设计.md`（施工加 `02-开发清单.md`），其余按需；**禁读 `<docs-root>/过旧文档梳理（永久不读）/`**；交测发版前过 `<docs-root>/common/代码自检与上线前核查清单.md`。
6. **看改动、守卫与测试**：
   - 看改动：`python -X utf8 "<fl-ai-universal>/scripts/safe_diff.py" --repo .`（范围加 `--stat`）；禁裸跑全量 `git diff` 或盲读大文件；仅多模型评审/接力读 `<fl-ai-universal>/multi-agent.md`
   - 静态守卫：`python -B -X utf8 scripts/agent_guard.py --mode diff`
   - 单元测试：`<替换为本项目离线单测命令，如 mvn test / pytest>`
