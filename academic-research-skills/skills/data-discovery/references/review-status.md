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
2. 阅读报告中的原问题、复审签回和最新修改依据。按“仍影响结论”“已限定的外推边界”“待复审”“作者事实或批准”“外部材料和许可”分栏。按该研究的设计检查支持结论的关键证据和边界，标明问题位置及最小必要处理。署名、实际贡献、授权、经费和伦理均须据实核对。仅在其余条件无缺口时才能说只差本人确认。
3. review_scope 区分 blind、targeted、academic 和 final。已交卷、已封存、当前版本与正式验收是不同判断。六席即使均写 PASS，只要仍有明确必改项也列为待修。普通复审只报告核查范围，原始意见逐项对照。缺失、冲突、已换稿或历史回执不足时保留未核实项，不追加派发。
4. 只根据已有同版验收记录、作者条件、引用、期刊资格和材料判断可投性。缺证据不能宣布可投。此命令不生成交付凭据，不进入投稿系统。需进一步执行时另按[审稿额度与停止条件](autonomy.md)办理。

The inventory reports existing evidence only. It neither initiates reviews nor authorizes submission.

同版六席封存后，academic_votes 仅汇总报告里明确写出的学术判定。current_findings 按末轮实际意见分列。判读方法见[学术整稿](upgrade49.md)。

每篇的 continuity 仅按观察到的历次记录统计消耗和缺口。跨版本或历史超额照实显示，剩余额度以原项目实际回执和预留记录核准。查询不会迁移、恢复或派审。
