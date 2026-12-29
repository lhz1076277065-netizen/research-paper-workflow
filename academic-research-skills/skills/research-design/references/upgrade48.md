# V4.8 · 仓库审计与交付实物

本文件适用于所有学科。下文的 wf 代表 python3 -B 后接本技能的 scripts/workflow.py。先根据真实研究任务和期刊确定范围，不把仓库清单当作所有项目的必跑软件。正式研究沿原项目续作，查记录时只读。

## 只读审计

执行 `wf repository-audit --manifest audit.json`。本地 JSON 包含 project_id（原项目 ID）、paper（当前 Word 的绝对路径）、phases（主阶段及明确关联的 phase.json 绝对路径数组）。默认检查 FULL、期刊和打包，局部检查可提供非空的 required 步骤名数组。实际登记阶段、父项目、原始输入、固定源文件、工作报告、输出、依赖和原生进程回执均要核对。缺项退出 2 并保留 JSON。无论结果如何都不自动派审、联网、上传或更改原项目。历史阶段与异版证据另列，禁止把已安装、准备完成、日志中提到仓库或相似文件名算作正式完成。

- current 表示当前有效的正式专业记录。writing 与 final-expression 核对输出 Word，review 核对输入 Word，核引和打包核对登记版本。其余阶段还应单独核对交付图件、实证分支、期刊目标、授权和实际审稿链。诊断、上游失效、旧版本记录不计作本稿通过。未找到证据表示在已查范围不能证实。
- 按角色区分 primary 和允许的替代路线。原生进程按记录摘要去重，另列工具、仓库、提交、原件指纹、退出码和 findings。adapted_in_host 表示宿主按指南完成的工作。附带别的脚本不能证明该步骤的主程序被执行。汇报时另列不适用、未启动、诊断运行、历史完成和当前覆盖。普通同行审查步骤不能替代六位真实独立席位。
- 额外检查基于实际研究。新稿无需强制调用回复审稿、发表后维护、幻灯片及工作台。已有审稿意见、需要伦理核查或处理特定材料时分别增加角色。正式结论由 deliver 及对应专项共同决定。旧项目的未决事项和新局部成果同时呈现。
- 独立 native-run 的结果可直接 native-check。正式步骤用相同角色、当前项目 --root、原输入顺序及 --destination 指向已登记的输入或输出目录。程序从阶段记录验证步骤 ID。禁止借用其他项目的回执或去掉步骤 ID 再验证。

## 图件与终稿

`wf package-inventory --manifest package.json` 读取 archive（交付 ZIP 绝对路径）及 paper（Word 绝对路径）。列出包内路径和摘要、独立图和 PDF 候选、各 Word 的 word/media。不会解压到磁盘。核对补图、补充材料、图注、实际数据来源和稿内缩印，独立列出头像、装饰及普通文档。多页 PDF 和嵌套补充材料还需按页核实，清单不能证明每页内容正确。

图件按用途送检。EPS、SVG、常规位图可直接执行 check_figure。非标准名的出版 PDF 旁放置文件全名加 .native.json，内容为绑定 sha256 和 role 的 JSON。role 可选 figure、preview、portrait，普通 PDF 文档用 manuscript。只在私有工作目录放置用途声明。预览、照片与出版件分开，真实原件不能标成预览跳过。EPS、SVG 等另做受控本地预览，限制外部资源与文件写入，记录程序、参数、输入及预览指纹。不可把预览结果写成原件结果。按实际刊印宽度核对有效字号、点线、文字遮挡、图注、灰度、单位、方向、分母和不确定性。根据工具诊断及实物交叉验证，不凭退出码判断科学质量。

完整交付在 verification46.md 的清单基础上补齐以下字段。局部任务不会自动取得完整交付资格。

1. archive 指向实交 ZIP。files 列出除主稿外每个成员，发布成员与冻结文件逐项绑定。archive_name 是包内相对路径，默认文件名。仅供复核的附件单列 scope 为 review-only。主稿及附件不能重复登记，漏件必须显式处置。
2. receipts 中的 final-expression 对应正式 finish.json。必须在输出中找到包内 Word 的相同字节。通读问题、贡献、方法、结果、图注、结论、限制和声明，保留负面结果、探索性质、不确定性和伦理边界。没有必要改字时以另一输出路径交付字节一致副本和实质审读记录。变化时记录原句、修订和理由，重核受影响的引文与数值。结论声称全部成立时按限定条件、分组和例外逐行核验。
3. images 以 inventory 返回的每个图件键为索引，含 sha256、kind 和非空 reason。非科研图分类为 portrait、decoration 或 document。无候选图时提供空对象。科研图 kind 为 figure，另填 figure_id、location、data_check、print_check、receipt（正式 scientific-visualization 的 finish.json）和 evidence（复核记录的 path、sha256 对象）。EPS、SVG 或仅能看预览的格式另填 preview（同类引用）和 conversion（转换命令及说明）。相同内容在多个位置出现时共用检查，逐处核对位置。核验完成后若修改图件，须同步核查 Word、附件和实交 ZIP。

## 变更范围

仅容器变化需确认内部所有成员一致，优先恢复受审字节。字节不同不能自动签回。身份变化重核匿名和作者资料，排版变化重核图文，论证或引用变化检查必要上下文，样本、方法或结果变化回到实证与相应独立审查。不确定时保守保留门槛。作者批准、科学审查、官方要求、专业步骤和平台回执分开记录。按原权限与额度处理缺项。

## 独立审稿记录接续

已完成独立审稿但原生末轮仍指向旧稿时，先保留所有历史记录。用新交付清单的可选 review_link 字段绑定本地接续 JSON 的 path、sha256，然后执行 wf review-link --manifest 新交付清单，再运行 wf deliver --manifest 同一清单。两者仅本机读取。接续成功仅表示证据可以关联。必须另读 science_passed、submission_pending、原生未决项和交付结论。不得仅根据命令退出码宣称通过。不得用本机制代开原生票、补签、清除异议、增加审稿额度或自动投稿。

接续 JSON 记录 project_id、parent（原会话 ID）、parent_log（会话 JSONL）、paper、word_sha、archive、zip_sha、source（送审快照目录）、snapshot_sha（review_link.fingerprint 对快照相对路径及文件 SHA-256 映射计算的值）、current（当前主张核验目录）、consistency 与 consistency_sha（主张核验清单及其 SHA-256）。每个席位用 seats 下的角色名登记 agent、log、paper、report 和 hash。报告需保留在以对应席位命名的目录，写明实读稿件指纹，并分别给出科学判决和投稿判决。所有路径均用本机绝对路径。仅使用用户授权的本地日志，不复制到外发材料。

更换稿件或改动附件时，登记 previous_archive 和 previous_sha，六个席位逐一附加 addendum、addendum_sha。核对各自独立派发、同版快照、实读输出、原席改后 Word 与 ZIP 指纹及终态。旧包没有留存或仅审读正文时，不推定整包获批。报告、日志、指标原文或版本无法验证时保持未决。非本机日志格式不能用手工拼凑的记录代替。新补阅读、方法复核及仓库调用标记为追溯工作，不能冒充原始预注册或实验前审查。
