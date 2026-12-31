---
name: manuscript-writing
description: "起草或整合证据驱动的论文；局部改写保持范围。"
metadata:
  version: "4.9.1"
---

# 证据与贡献驱动的完整论文写作

维护不启动科研。论文先运行
`python3 ~/.agents/skills/research-paper-workflow/scripts/workflow.py status`


先读[发现](references/discovery.md)。找反例，核专业边界及软件复现。
[逐篇联网核引文、投稿核栏目资格](references/publication-check.md)，不得只查格式。
1. 读[必调流程](references/mandatory-professional-flow.md)和[专业要求](references/role-v4.md)。路径 manuscript-writing，直调也要绑定项目。首次 init，已有状态续作。
2. 每步 begin 后实际打开返回的子技能与仓库入口，落实条款及支持资源。下一动作是 run 时执行并独立复核。禁止 host_fallback。
3. finish/check 通过才移交。失败自主修复，独立工作继续。14 库优先，证明确有缺口再扩展。

computational-autonomous 下 executor 是当前 Agent，research_model 是研究对象。自主选择方法，改造或新写代码，保留实际证据。
遵守[容量与访问](references/data-acquisition.md)的两项 200 GB 上限与授权。[阶段控制](references/phase-control.md)沿用原预算。无预算的计时脚本是可选工具，不作为日常前置。
