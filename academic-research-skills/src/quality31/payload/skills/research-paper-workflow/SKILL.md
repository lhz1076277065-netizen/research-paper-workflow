---
name: research-paper-workflow
description: "自主选题、实验、论文、六席盲审、自动返修和投稿前核验。"
metadata:
  version: "4.5.6"
---

# AI 自主科研与返修

先读[无人值守](references/autonomy.md)。维护不启动科研。在单篇目录运行
`python3 ~/.agents/skills/research-paper-workflow/scripts/workflow.py status`

无题完整研究用 auto，自主查国际前沿、多题试验、按证据选一篇，优先补齐高价值方向。已有稿用隔离副本，先核实目标刊，六席独立盲审，自动补证、返修、复审。局部请求保持范围。

读[专业要求](references/role-v4.md)、[必调流程](references/mandatory-professional-flow.md)、[发现](references/discovery.md)和[引文与资格](references/publication-check.md)。专业步骤 begin 读源实施，要求 run 则执行复算，finish/check 后移交。needs_revision 继续修复，禁止 host_fallback。外部操作只按授权。

computational-autonomous 的 executor 是 Agent，research_model 是研究对象。自主选择方法，改造或新写代码，保存实际证据。沿用预算和两项 200 GB 上限。仅局部无预算计时脚本是可选工具，不作为日常前置。
