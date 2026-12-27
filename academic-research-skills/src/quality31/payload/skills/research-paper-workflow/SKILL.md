---
name: research-paper-workflow
description: "论文选题、数据实验、写作、核引、独立盲审、返修和交付验收。维护排错不启动新研究。"
metadata:
  version: "4.6.1"
---

# AI 自主科研与返修

## 查询进度默认只读

只问完成度、是否能投、历史意见或稿件清单时，直接读取文件或运行 `python3 -B ~/.agents/skills/research-paper-workflow/scripts/workflow.py review-status --manifest 清单.json`。不启动主控、子任务、审稿、复算、网络或后台监视。禁止复用旧版通过票。按 [只读核查](references/review-status.md) 输出每篇的科学问题、仅需作者确认事项、其他材料缺口和复审范围。不要把限制条件全部当成待补实验。

## 审稿额度与停止条件（4.6.1）

每篇最多一次六席盲审、两轮定向复审。所有轮次在同一论文项目中管理，独立论文分目录。不得换名、换目录、换主控或直接调用其他模型绕过额度。跨会话委派仅由原主控推进一篇，发送方核对接收后结束，不持续轮询。用户要求节省额度或收尾时立即停止追加任务。

审前先核实作者资格、人工核验、伦理及权限，单列未决条件。对纯作者事项不启动返修或复审，对混合问题仅修可验证部分。只派有实质变化且有证据的原问题席位。无新证据、重复命题、预算用尽或失败即保留断点，不另开全审。更改证据仍须标明旧结论失效，不能自动派审。完整六席和定向核销分开，未通过仍标待核，绝不代签或投稿。以上限制优先于旧版自动继续及再次全审说明。


先读[无人值守](references/autonomy.md)。维护不启动科研。在单篇目录运行
`python3 ~/.agents/skills/research-paper-workflow/scripts/workflow.py status`

无题完整研究用 auto，自主查国际前沿、多题试验、按证据选一篇，优先补齐高价值方向。已有稿用隔离副本，先核实目标刊，六席独立盲审，自动补证、返修、复审。局部请求保持范围。

读[专业要求](references/role-v4.md)、[必调流程](references/mandatory-professional-flow.md)、[发现](references/discovery.md)和[引文与资格](references/publication-check.md)。专业步骤 begin 读源实施，要求 run 则执行复算，finish/check 后移交。needs_revision 继续修复，禁止 host_fallback。外部操作只按授权。

computational-autonomous 的 executor 是 Agent，research_model 是研究对象。自主选择方法，改造或新写代码，保存实际证据。沿用预算和两项 200 GB 上限。仅局部无预算计时脚本是可选工具，不作为日常前置。


先读[证据与交付](references/verification46.md)。进入写作前跑反证和最简单对照，主控按材料用途调度工具。批量命令用 sequence，返回码和内部结果分别检查。结束、暂停恢复或回答完成度时，运行 deliver，逐项列已核、待证、作者条件及可继续的工作。只报告实派席位，不能把部分复审写成全稿通过。提交另需明确授权。
