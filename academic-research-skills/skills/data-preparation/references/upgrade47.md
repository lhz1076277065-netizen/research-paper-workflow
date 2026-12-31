# V4.7 续作、设计预审和整稿验收

下文用 `wf` 代表 `python3 -B ~/.agents/skills/research-paper-workflow/scripts/workflow.py`。每篇论文由一个主控在一个持久项目中处理。进度查询、维护、安装不恢复任何作业。

## 接管与复用

1. `wf continuity --root 项目` 只读盘点现有自动项目或专业阶段。核对身份、稿件及附件、研究分支、原始执行和审稿回执、待核项、作者记录与剩余额度。旧材料按原标准标注，缺证据先保留并补核。已发现变动只复核相应证据和下游依赖。不要重建项目、重跑无关试验或改写旧回执。
2. 明确续作且可以调度时，自动项目用 `wf resume --root 项目`，首次升级归档原状态。常规阶段继续用 `status`、`begin`、`finish` 和 `check`，保留原阶段版本和证据。跨目录的核验任务关联原项目。不允许另开首审重置额度。已有完整终稿任务沿用已记录范围。仅当原授权明确包含整稿验收和派审但未记录时补 `--final-scope`。新建的完整科研与终稿任务从 `auto --final-scope` 开始。只要求定向复核时不加此参数。
3. 作者证据只存在项目私有区。先找本人原始答复，按原问题、适用范围核对。`wf record-confirmations --root 项目 --manifest 本地清单.json` 接收 continuity 的 project 及 answers 数组。每项有稳定的 key、kind（identity、contribution、funding、conflict、rights、ethics、disclosure 或 other）、source（项目内原答复相对路径）、sha256、quote（含问题与回答的唯一原文）、depends_on（相关事实文件相对路径到 SHA256）。变更需核回原文后提供 supersedes 为上次 receipt。只记录定位信息和摘要。on_file 需回读原文后沿用，recheck 仅复核所涉事实。已明确的不要再问。只集中询问仍需本人判断的事项。确认事实不自动关闭审稿问题，不授权签署、付费、投稿、上传或公开。私有记录和授权文件不得放进送审件或公共仓库。
4. 确定性本地准备、分析与复算从首次 `run` 加 `--deterministic`，声明全部依赖和输出。同一步重入核对程序、复核程序、环境、输入、依赖、产物及日志，一致时返回 reused 与 new_processes=0。随机、联网、外部状态或依赖不明时不用。只改行文时复用未变的实证步骤，重核相应主张、数字和引文。

## 设计与反证

保留用户限定的主题。开放任务比较多个不同方向，查近期原文、时间窗口、最近邻差异、现实需求、伦理与数据可得性。先打开指定仓库，记录具体用到的条款、运行命令和产物。缺口经核实后再走[专业扩展](mandatory-professional-flow.md)。不把有安装路径说成执行过程序。

按 `research47.instructions()` 的字段形成 candidates.json。每个候选的 screen 对照研究类型和学科要求，列出可推翻判据、独立性、基线、对手解释和取舍理由。高价值方向先补证。保留无法继续的路线和失败证据。以确实执行的预实验为准，空效应和反例均有效。ranking.json 留存全部候选，按分值依次处理合格方向，只完成一篇。正式试验 plan.json 的 candidate、kind、science 与选中的 id、screen.kind、screen.plan 对应。预实验不可冒充独立验证。主分析、独立复核各用一条直接的 python3 命令。定量和混合研究复算，纯非数值研究追溯原文和反例。遇到新反证收窄结论或转向，保留原记录及理由。

## 独立复核

按[审稿协议](autonomy.md)执行一次六席首审、默认最多两轮复审。明确追加授权或只做学术整稿复核时见[追加与恢复](upgrade49.md)。按原问题 ID 分开记录修正、举证反驳、待核和作者事项。反驳需有明确理由、实质证据和独立原席核销。按 adjudication 查处置结果，不以主控自评代替签回。

若首轮定向复审已经逐项核销、同版稿件和全部附件未变、确有整稿授权且仍有一轮，自动主控进入 acceptance。手动衔接用 `wf recheck --panel-root 已封存定向轮 --root 独立末轮目录 --snapshot 同版净稿 --final-scope`，不传 assignments。六席独立重读，不复用旧票。中断续办使用同一目录和回执，不重复预扣。无授权、暂停、未决、证据不足、版本变动或超限则停止派发。普通复审仍须提供变更与问题清单。已通过的同版终稿只核对回执，不再送审。

## 一致性协议

在净稿目录外生成 consistency.json。`wf consistency --root 净稿目录 --manifest consistency.json` 回读实际文件。自动项目 terminal 在 input 旁生成，在 verdict.json 的 material_conflicts 数组列未解决的差异和位置，确无差异填空数组。完整专业交付在 deliver 的清单填写 consistency 文件路径，按末轮 editor/input 核对。保留核引、栏目和特刊资格单独核验。

- files 是净稿目录内全部相对路径到 SHA256 的映射，含 Word、venue.json、附录、图表、代码、数据和支持材料。kind 与 venue.json 的 study_kind 一致，默认 quantitative。核对 title、abstract、body 的 sections，每个键对应一个定位对象，file 为 paper.docx，quote 为能在 Word 中唯一定位的连续原文。
- claims 逐条列关键主张。每项记录唯一 id、value、source 定位对象和 mentions 定位对象数组。source 指向净稿内原始输出或原文，mentions 至少含 Word，列全摘要、正文、表格、图注、附录、附信等重复出现处。定位对象均含 file 和唯一 quote。定量主张用字符串形式的同一完整数值。单位换算、舍入、方向和不同分母单独核算，提供可复算的显示值对照表。非数值主张用共同原文短语，另核上下文。二进制图表配套可读数据、图注及生成依据，并实际打开图像核对。
- 自动比对确认文件版本和所列片段，不能证明覆盖全部主张或语义正确。逐项核对标题范围、数字方向、单位、代码复算、图表、数据许可、披露与投稿材料。差异返回具体位置，解决后按变动范围重新核验。只交付内部候选，任何外部动作都须单独授权。
