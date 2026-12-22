# AGENTS.md · fl-ai-business 自用

> 本文件只管维护本仓。分发给企业业务项目的模板在 `templates/AGENTS.md`，别把本文件复制出去。

1. **通用底线**：遵循 `fl-ai-universal` 的 1～5 条通用底线（Git 边界、实跑举证、改动克制与临时文件、动手前复述与先确认、省上下文看改动）。
2. **测试与自检命令**：零依赖，只需 Python 3：
   - `python -B -X utf8 -m unittest discover -s scripts -p "test_*.py" -v`
   - `python -B -X utf8 -m unittest discover -s hooks -p "test_*.py" -v`
   - `python -B -X utf8 scripts/agent_guard.py --mode all`
3. **改模板要连带检查**：`templates/AGENTS.md` 受 `test_agent_guard.py` 字节预算与关键字单测约束；`templates/requirement/01-需求与设计.md` 契约卡结构受 `check_contract_card` 校验；改动后必须跑全量测试。
4. **文档分工**：`README.md` 给人看与导航，`AI_SETUP.md` 给执行接入/升级的 AI，`scripts/README.md` 与 `hooks/README.md` 分别是静态守卫与 `Stop` 钩子的唯一维护点，多模型主规范归 `fl-ai-universal/multi-agent.md`，同一事实只写一处。
