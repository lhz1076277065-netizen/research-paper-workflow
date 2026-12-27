# V4.6 证据与交付

## 审稿额度与停止条件（4.6.1）

每篇最多一次六席盲审、两轮定向复审。所有轮次在同一论文项目中管理，独立论文分目录。不得换名、换目录、换主控或直接调用其他模型绕过额度。跨会话委派仅由原主控推进一篇，发送方核对接收后结束，不持续轮询。用户要求节省额度或收尾时立即停止追加任务。

审前先核实作者资格、人工核验、伦理及权限，单列未决条件。对纯作者事项不启动返修或复审，对混合问题仅修可验证部分。只派有实质变化且有证据的原问题席位。无新证据、重复命题、预算用尽或失败即保留断点，不另开全审。更改证据仍须标明旧结论失效，不能自动派审。完整六席和定向核销分开，未通过仍标待核，绝不代签或投稿。以上限制优先于旧版自动继续及再次全审说明。


主控在论文任务开始先读 status，随后只读本次步骤的相关协议。以下命令均由 Agent 在论文目录执行，wf 指 python3 ~/.agents/skills/research-paper-workflow/scripts/workflow.py。维护和回归不用初始化真实研究。

## 续作与任务接管

- 同一研究先查 status。子目录误入初始化时用 wf init --resume-existing --steps 对应步骤，按返回的 next 在原阶段补缺，不覆盖父目录。独立核验用同级新目录 wf init --goal 核验目标 --root 新目录 --parent-project 原项目 --steps 对应步骤。
- 多步执行用 wf sequence --manifest 批次.json --destination 全新回执目录。批次文件含绝对路径 root 和 jobs 数组，每项 args 是工作流子命令与参数组成的列表，例如 {"args":["check","research-design"]}。逐项检查 exit、signal、status、log 和关联的进程回执，另有子命令时保留 children 的结构化退出信息。禁止 shell 串联后只取最后一个返回值。未知结构、发现项和内层失败必须先处理再继续。只读瞬时联网错误至多重试一次。外层运行中的任务先查真实进程，未证实结束时不可重复启动。
- 交接清单 events 按时序记录 id、owner 和 status。无派生工作显式登记空数组，缺失不得当成已完成。以分派 assigned 开始，中断 interrupted 或失败 failed 后，原负责人以带 reason 的 running 续办，新负责人以带 from 和 reason 的 taken_over 接管。已完成记录不可覆盖。完成 completed 需 artifacts 文件凭据数组及 receipt 回执文件凭据。回执 JSON 内的 id、owner、status、artifacts 必须一致。每个文件凭据均含绝对路径 path 与 sha256。未完成的子任务不计入成果。
- 不用单个 active、cancelled、completed 或步骤交接证明整稿完成。检查 progress 的当前目录、未齐项、历史取消和实际校验。

supervise 如发现未通过、执行凭据失效、必改项或暂停，仍输出诊断并返回 2。

## 实验与写作

新建 full 项目自动执行反证要求。独立 focused 设计、复算或写作用 begin 的 --science 选项。按 work.json 的 science 逐项填写，使用脚本目录的 python3 science46.py example 查看结果格式。设计文件列主张、分析单位、独立性、简单基线、能够推翻主张的结果。研究计划不变，试验后按配平、加权、平票排序、交叉重叠、代理指标以及适用领域追加反证，保留不利结果。事后分析标为探索性。

复算 run 的 --output 须含实测结果 JSON。用独立检查器拒绝缺失、全零伪解、越界、分母替换，允许合法多解。把压缩包解到空目录，检查清单、代码、环境和原始质量字段，实跑并比对后用 python3 science46.py bundle 包路径 生成清单，填入 science.archives。分别报告原始重建、派生复算、归档重放和重新生成。先补实验或缩小主张，同步标题、摘要、正文、图表与附信，再进入交付。

## 原生程序

- 指定仓库优先。回执 records 或 calls、输入、脚本、命令、输出摘要和诊断共同证明执行。新进程与 reused_checks 分开统计。对同一角色、输入内容、预处理、程序、依赖、参数和运行环境均相同的无网络确定性表格检查，native-run 可传 --reuse-native 旧目录/native.json。独立评审与联网核验不可复用为新执行。
- 用途不明时为原件 data.csv 写同级 data.csv.native.json，结构如 {"sha256":"实际原件散列","role":"table","columns":{"id":"identifier","flags":"calendar","value":"numeric"}}。支持 text、source、manuscript、cover_letter。稿件和投稿信必须检查未决信息。原文走证据核验。盲审私有声明放 .local-evidence/同相对路径.native.json，不放进审稿输入。
- 已识别站点说明头保留原件与映射，未知结构和尾行污染隔离，必须回源复核。字段不可据报错直接删行。日历编码保留前导零，数值聚合超界保留错误依据。

## 引用与刊物

正式核引沿用 publication-check.md。逐条联网查作者顺序、题名、载体、年份、DOI 或无 DOI 依据。保存 edition_receipt。edition_check.source_id 对应 DOI 或馆藏号。record 绑定注明 official 与 at 的出版页或注册记录，含 url、locator、file、quote。查撤稿、勘误、修订和原版本，写明 reason。无变化用 checked，有更正用 correction_accounted_for 并附 correction 证据和 impact，未匹配时补核权威来源及 fallback_reason。撤稿信号不可标通过。

逐处打开合法全文，核对引文上下文并标定原文位置。wf support-anchors --manifest references.json 计算当前引用和证据的 support_anchor，按文献号与行填入对应 claim。每条 comparison 的 object、endpoint、direction、denominator、scope 分别写主张短语 claim、原文短语 source、关系 matches 或 narrower、逐项理由 reason。仅确无方向或分母才选 not_applicable 并解释。对象、终点或方向不一致时改稿或标 unsupported，摘要或缺全文不得通过。定位成功不代表语义已证。

venue.policy_checks 分别核对 section、invitation、deadline、fees、ai、data、eligibility。每项 rule 是 rules 的零基索引，excerpt 为官网逐字摘录，basis 说明本稿适用性，证实后 status 为 verified。特刊 deadline.value 与带时区截止日期一致，日期须在原文中。换刊重查，缺表单只给公开规则结论。未获授权不得进入账户或代替作者确认。

## 独立审读与交付

各席独立读指南和输入，保留命令中实际回显的内容与位置。编号沿用原意见 ID，复审逐条写“核销 ID | fixed 或 rebutted 或 open 三选一 | 具体证据与判断”。新增问题另列。未派、沿用、失效及待作者确认均需分列，不以 PASS 消除重大条件。

由主控在项目生成 .research-v4/delivery.json。project_id 是主阶段 ID，paper 为交付 Word，phases 列主阶段和已关联核验阶段的 phase.json 路径，panels 以时间顺序列冻结目录，ledgers 列所有候选 references.json 路径。files 逐个登记附件的 path、sha256、role、snapshot_key，后者为受审材料中的相对路径。receipts 将 robustness-reproducibility、manuscript-writing、submission-packaging 对应到各自当前 finish.json。events 记录派生工作。全部工作文件用绝对路径，独立项目必须关联父项目。

交付前运行 wf deliver --manifest 清单路径 --destination 新结果.json。已知阻断时退出 2，保留汇总和下一步。按 summary、review、citations、evidence 和 next 报告研究边界、复算层级、附件版本、实派席位、待核及作者事项。自动研究的内部候选与投稿前正式材料验收分开。历史证据不能自动升级为新标准通过。任何输出均不授予外部提交权限。

### 由原文数据推算的百分比
未在原文直接出现的百分比需要在该 claim 的 `derived_percentages` 中逐一登记。
每条记录提供 `display`（含百分号、正负号和稿内精度）、`method` 和有序的 `operands`。
每个输入为 `{"evidence":0,"value":"12.5"}`，从 0 开始指向该 claim 已查验的全文摘录，保留数字原貌。
`relative_change` 计算 (a/b−1)×100，`ratio_of_means_change` 计算 ((a/b)/(c/d)−1)×100。
核算后按显示精度四舍五入。缺项、分母为零或复算不符均须处理。更改计算须重新生成绑定值。
正文要明示为推算，仍须逐项核实组别、单位、方向、分母和适用范围。

冻结审稿材料中的 venue.json 必须给出 journal、type、section、route（regular 或 special）和 collection（特刊名或 none）。4.6 终检逐项比对期刊回执，缺项或切换栏目需重新核验。历史记录可读，不能据此免去新检查。

sequence 的每次 attempt 在 result 下记录 schema、operation、missing、optional 和 status。discovery 和 findings 明确区分 absent、null、present。缺必要字段、未知结构和未支持的版本均保留原日志，不得用缺省空列表推断核验通过。
