# 只读审稿核查 · Offline review status

只查进度时读取本地记录，不派发研究或审稿任务，不查询外部服务。清单按论文分别维护。每个键唯一，使用绝对路径，按真实轮次从早到晚列出所有审稿目录。目录必须包含 snapshot.json，允许未完成的轮次。不要把另一篇的目录、旧稿或投稿包副本混入。缺少清单时可直接读原始回执。
Use one entry per paper, absolute paths and the actual chronological sequence of review folders. Keep manifests and reports private.

```json
{"study":{"paper":"/project/current.docx","rounds":["/project/panel1","/project/followup2"]}}
```

```sh
python3 -B ~/.agents/skills/research-paper-workflow/scripts/workflow.py review-status --manifest papers.json
```

1. 核实项目、稿件散列、审稿席位、原报告和日志。最后一轮已交卷不等于全轮封存。未完成的轮次只报告已收到的意见，不替缺席者投票。用实派角色和原始线程去重，禁止跨稿累加通过票。新版 Word 有差异时，明确标注上一版评审的时效。稿件目录名和修改日期不能证明版本关系。
2. 阅读报告中的原问题、复审签回和最新修改依据。按“仍影响结论”“已限定的外推边界”“待复审”“作者事实或批准”“外部材料和许可”分栏。检查对照是否同预算、分母是否一致、训练及留出是否共享单位、加权与缺失是否影响方向、实验结果是否已写回正文。表格列出位置和最小下一步。作者姓名、贡献、监督、经费、冲突、许可和批准不得由模型代填。仅在没有其他缺口时才可写只差作者确认。
3. 如果存在复审意见，按原编号核对。正文或附件变更会使相关证据失效，保留未决状态。没有新证据、仅有作者事实或上游超时，停止自动派单，先核对原回执。避免对同一论文在多个目录或不同会话重新发起整轮。每篇在独立工作目录维护一次首审和最多两次定向复审的额度。发送方按授权发一次，核对接收即结束。
4. 此命令只做证据盘点，不核发许可。即使 six_votes_only 也须另核原有同版验收记录、未决条件、期刊资格、材料和作者授权。没有有效证据时不得宣称可以投稿。未授权外部操作时不进入投稿系统。

The output separates missing seats, revised papers, targeted rechecks and full votes. It does not check scientific validity or issue clearance. A changed manuscript, expired permissions or missing evidence requires separate verification.
