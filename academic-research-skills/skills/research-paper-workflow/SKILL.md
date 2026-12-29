---
name: research-paper-workflow
description: "论文选题、数据实验、写作、核引、独立盲审、返修和交付验收。维护排错不启动新研究。"
metadata:
  version: "4.8.0"
---

# AI 自主科研与返修

## 先判断任务范围

- 核查仓库调用、图件或交付时先读[仓库审计与实物清单](references/upgrade48.md)。查记录用只读 repository-audit。正式交付逐项匹配实际包和终版回执。

- 维护、安装或测试只处理工具。查进度、可投性、稿件清单或历史意见时，只读现有证据，按[只读核查](references/review-status.md)运行 `review-status` 或直接查原始记录。在此结束，不初始化研究，不派审、不联网、不运行交付或监视。
- 局部任务只做指定范围。独立审稿席只执行本席任务，不启动总控或其他会话。暂停、禁止派发或仅要求报告时，不恢复后台任务。
- 有明确研究请求时，在单篇目录执行 `python3 -B ~/.agents/skills/research-paper-workflow/scripts/workflow.py status`，先识别已有项目、稿件版本及预算。已有项目沿原目录续作，独立研究分目录。无题且获授权开展完整研究时才使用 `auto`。保留用户给定的问题、材料、期刊和限制。

## 在原项目接续

已有项目先按[续作与预审](references/upgrade47.md)运行 `continuity`。新项目从设计预审开始。明确续作才升级旧项目。已确认且仍适用的作者事实沿用。只有明确要求整稿验收且允许派审时使用 `--final-scope`。定向核销完成后若仍有额度，自动用剩余一轮验证同一版整稿。已完成、暂停或仅查进度时不派发。

## 执行与验收

1. 按[自主研究](references/autonomy.md)和[专业要求](references/role-v4.md)推进。完整探索比较前沿候选与真实证据，优先解决高价值方向的缺口，择优完成一篇。按研究类型选择[发现与反证](references/discovery.md)，采用项目自己的指标、数据字典、原始材料和标准。
2. 按[专业流程](references/mandatory-professional-flow.md)打开对应仓库固定入口并实际应用。需要 run 时执行和复核，finish/check 后移交。遵守用户预算及容量约束。记清原生程序与宿主适配的区别，禁止虚构调用。计算研究由 Agent 自主选方法，研究模型是研究对象。
3. [核引及期刊资格](references/publication-check.md)按当前稿逐处核对合法原文和官方规则。按[审稿与停止条件](references/autonomy.md)区分六席首审、定向核销和终稿验收。每篇至多一次首审和两轮复审，终稿复核占复审额度。局部复审不能代表整稿通过。
4. 仅正式交付按[证据与交付](references/verification46.md)核验。按一致性协议核对主张、图表与材料。分别报告科学问题、材料缺口和需本人据实确认的事项。内部候选、可投性和实际投稿分别记录，任何审稿结果均不授权对外操作。
