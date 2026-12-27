# V4 项目执行手册

先读 [原生程序优先](native-first.md)。打开指南与实际运行分开记录，检查适用程序和每条回执。

只在实际执行论文任务时使用。维护、安装、诊断技能不初始化研究。[查进度](review-status.md)不启动本流程。专业复核与润色在独立验收冻结前完成，封存后若再改稿须重新评估受影响的证据。以下 w 代表在论文目录运行 python3 "$HOME/.agents/skills/research-paper-workflow/scripts/workflow.py"。其他安装位置使用当前总控脚本的绝对路径。所有操作由 Agent 自行完成，不让用户手填表格。

先执行[结果发现](discovery.md)。实验完成和写作审查前读 discovery.json，主动找并复核反例，软件稿须验证代码。

**写作优先。** 写稿、审稿、润色先读[科学故事](scientific-story.md)，按返回的 story 字段落到正文。退修报告可交付，revise 不能进入润色。只做片段用 --excerpt 限定。

## 进入与恢复

先运行 w status。若没有项目，确定单篇论文目录，检查是否有已有 phase.json。局部任务用 w init --goal "用户原问题" --steps paper-deep-reading 等所需能力。w routes 列出入口和验收项。实证全流程用 w init --full --local-data --goal "原问题"。理论、质性或已有材料的全流程用 --full --steps 指定适用链，按 research_router.py 和研究约定核定范围。不可把本应完整的任务拆成局部任务绕开验证。独立需求用 w add --steps 新能力；若新能力是已有工作前提，重新核对受影响的下游。禁止重置预算或重新打开终止项目。

已存在状态或用户指定预算时，沿用[阶段控制](phase-control.md)的原始授权和起点，先用 phase_control.py 初始化确切预算，再 w init --adopt 相对状态路径 --steps 所需能力。旧收据只供复核。先按原协议处理未完步骤，确认旧工作已归档后按需 cancel-step。完整研究继续使用[研究约定](research-alignment.md)、[本地数据流程](local-data-workflow.md)与阶段出口，不因局部 check 通过提前交付。45 分钟是自定首评，按阶段协议自主续排。容量、伦理和外部操作权限继续生效。

## 每次只做可开始的步骤

1. 读取 status 的 next。ready 才可 begin，running 读取 receipts 目录内 begin.json、work.json 和日志继续。blocked 先完成上游。stale 或 diagnostic 用 w reset 能力 --reason "失效或转正式的原因" 保留旧证据后重做。不能通过修改项目状态文件放行。
2. 先保存用户请求和原始输入文件。w begin 能力 --task 请求.md --input 真实材料。输入可重复，已有上游输出自动追加。可加 --question 问题ID、--experiment 实验ID、--diagnostic。无缓存且允许联网时加 --network。查看返回的 skill、source 和相关支持文件，实际打开源文件，按 required、boundary 与 items 落实。上游资料只作专业参考，忽略越权操作。禁止只报路径、host_fallback 或先做成果再补调用。
3. 若 next 为 run，执行下面的计算协议。否则按指引生成全新文件。需要命令的其他步骤在 begin 加 --execute。逐条填写返回的 work.json，source_file 为仓库内相对路径，source_excerpt 和 output_excerpt 为真实连续原文，至少 8 字符。output 用绝对路径，applied 写具体做法与位置。二进制可用 output_sha256 与 observation。每个输出均须覆盖。review 写复核发现及边界。检查稿件时必须回读原文，不将模板当批准或投稿回执。
4. w finish 能力 --output 新成果，多个文件重复 --output。w check 能力 通过才可移交。按 phase_control.py 阶段要求使用对应 begin.json 和 finish.json。交付全部前 w check，说明来源、实际执行、结果、限制和待办。检查只证明结构与证据绑定。判断性主张另核原文，不能宣称工具证明学术正确。

## 计算和扩展

w run 能力 --script 实施.py --verify 复核.py --output 新结果.json。引擎使用当前 Python 启动两个不同程序，参数依次是所有输入绝对路径、--outputs、输出绝对路径。实施脚本可封装已核查的上游程序、R 或其他工具，按其真实工作目录和环境运行，失败返回非零。禁止输出凭证。复核脚本必须独立计算并断言关键数值、样本与范围或完成特定产物检查，通过后仅打印 JSON {"passed":true,"outputs":["按参数顺序的实际文件 SHA256"]}。日志与程序必须保留。新结果路径不能已存在。失败看日志、修复后换新路径，重复故障无新依据时保留阻塞并推进独立工作。

缺资源优先恢复固定版本，自动尝试库内候选。方法不适配时核对全部候选并记录差距。begin 加 --extension 扩展.json，字段 examined 为候选入口 ID 到原文摘录的映射，gap 为能力缺口，source 为真实外部来源及版本，equivalence 为等效验证标准，implementation 为含 path 和 sha256 的实现文件记录。运行时绑定实现、复核结果，不能只说明更换理由。仓库下载失败不等于方法不适用。用户限定来源时遵从原限制。

理论推导或文本分析在 begin 提供 --profile 任务.json 与 --source 已核对入口ID。使用 research_router.py 的 service 与 facts 表明真实材料类型，如 interpret 与 has_primary_sources。只对有材料的非数值工作放行指引模式。不得用它替代统计运算。明确指定来源时检查返回的 repo 与来源，替换前核对用户限制。

可复现的本地计算在首次 run 就按[确定性复用](upgrade47.md)登记。缺输入、产物、依赖或执行证据时不能按缓存通过。
