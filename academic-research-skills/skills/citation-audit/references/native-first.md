# 原生程序优先

正式论文项目先用 workflow.py（下称 w）执行 native-prepare 核对入口，再用 begin。w native-prepare --network 可补取缺失的固定文件，不覆盖本地修改。优先使用 ~/.cache/research-workflow/native45/bin/python，缺失则使用当前解释器。依赖清单见 native-environment.json。缺少环境时用 uv venv --python 3.12 在上述独立目录建立环境，按清单安装并重试。PDF 字体与元数据检查另需 Poppler。未经许可不得发送论文、数据、私有检索词或账号信息。

## 执行与验收

1. 检查 14 个固定仓库，先核对当前角色和任务边界内的程序。w begin 自动检查显式输入，w finish 检查实际输出与 run 的资产，w check 只复验。提供真实表、稿、图、附件，不能只交说明文件。auto 工作者和 panel 使用隔离检查，程序报告不进入盲审净稿。角色指南中的专业判断和独立复算照常完成。
2. 每个 native.json 中的 calls 链接 process.json。查看 command、cwd、输入和转换副本、脚本、进程、退出码、stdout.log、stderr.log 和额外文件。findings 表示程序有效运行且发现问题，逐条处置后才能报告科研结论。failed 须修复依赖、输入或适配并保留原失败记录。没有适配时为 not_applicable，记录具体原因并检查仓库其他程序。发现适用但尚未登记的程序时，按固定提交和 Git blob 校验、阅读源码、增加适配与测试再跑，禁止以已读指南、help、自报或无关示例代替。
3. 区分执行主仓库、辅助仓库和无原生调用。不得把发现项标成通过。不得把 BibTeX 转换结果当作原始书目真实性，不能从列级正态性筛查直接推断效应。每条引文仍按 publication-check.md 联网查原文。
4. 旧版已经冻结的完成记录不追认原生执行。旧未完步骤保留并 reset 后重新 begin。复查现有稿可单独执行以下命令，不改稿件。

```sh
w native-run --destination 新目录 --input paper.docx --input paper.pdf --input Fig1.png --input Fig1.pdf --input results.csv
w native-check --destination 上一目录 --input paper.docx --input paper.pdf --input Fig1.png --input Fig1.pdf --input results.csv
```

不指定角色即检查论文组合。指定角色时用 w native-run manuscript-review 等。命令只运行已登记程序，不执行论文中携带的代码。转换副本可能含敏感信息，归档在本地私有目录。输入可用 Markdown、Word、文本、PDF、CSV、TSV、BibTeX、栅格图。图件 PDF 名称包含 Fig、figure 或图。程序输入原始文件、稿件衍生文本或从稿件提取的临时书目均单独记录。

## 特定接口

- literature-discovery、topic-novelty、citation-audit 的 public-query.json 仅放已发表 title 与 doi 两字段，必须显式 --network。ResearchStudio 执行题名检索，K-Dense 按 DOI 提取，核对返回标识符。没有适用公开检索条件时不得把未公开内容外传。
- robustness-reproducibility 的 evidence-claims.json 是 value、source 列表，source 仅为同目录文件名。原生检查仅验证数值存在。results_validation.md 用 PaperSpine 核查贡献与结果对应表。
- research-design 可输入 randomization.json（n、arms、seed），只为新实验分配，不重写历史分组。presentation 接受 codex-ppt 的 slides-spec.json，生成任务单，不调用图片服务。authorship.json 必须遵循 K-Dense authorship schema 1.0，不得替作者确认。
- 图件脚本只静态检查。预览用真实 PDF 渲图。绘图示例和训练项目无匹配用途时不运行。正常执行不要切换到脱离当前任务的通用演示。

核查数表时请为 evidence-claims.json 的每项提供 row（从 1 开始的正文行号）和 column（精确列名）。程序逐格转换再调用上游检查器，保留原表、坐标和转换材料。缺少坐标只能证明表中存在该值，不能证明它属于指定行列。书目转换会将可识别的作者列表分隔符映射为 BibTeX 的 and，保留原始来源供核查。

## 声明、缩写与手动提示

稿件旁的「原文件名.review.json」是可选的本地审阅记录。由执行者检查稿件、保密边界与原件后据实写入。用 sha256 绑定原件，local_review 记录 scope=local_only、policy、checked、decision 和布尔 completed、policy_checked。不得为消除警告自动生成通过结论。labels 只收录附具体原因的代码、专名与已解释记号。declarations 逐项记录 line、text、scope、status（limited 或 supported）及 sources，每个来源带 file（path 和 sha256）、quote。证据只注入临时审计文本。limited 仍列入待复核。审阅记录不代替期刊审批、作者确认或语义复核。

正文、摘要与书目要分开检查。同一原文在多环节触发应按原件摘要合并诊断，同时保留每次运行。MANUAL 需要回读 PDF 信息，不能仅因出现此字样认定泄露。图件字体警告用 pdffonts 核对实际嵌入列和字体名。小样本提示不授权公开个体数据。程序检查通过不代表投稿资格。

### 盲审材料隔离

panel 和 recheck 先逐行核对 paper.docx 与 paper.txt，内容不同须先更正。只将一致的 Word 送往原生程序。sources 中的参考资料仍供各席独立阅读，不按待投稿件检查。复核说明放在本轮目录 .local-evidence 下，使用与净稿相同的相对路径加 .review.json 后缀，必须与当前文件哈希和原始依据相符。不得把该说明或前轮评语写入净稿。审稿材料与原生检查材料分开冻结，.native-materials 仅供本机核验。旧轮按当时规则复验。

多面板图在最终布局绘制后调用原仓库 require_matplotlib_panel_alignment，保留真实 matplotlib_layout_manifest 为 panel-layout.json。把该文件与绘图脚本、实际图件一起传给 scientific-visualization 或 native-run。新版以 --strict 调用固定版本的 audit_panel_alignment.py。无有效几何比较时不可判为已核对；对齐只证明几何布局，不验证科学含义。不要只在注释内写入函数名。

终稿打包前逐一比对主文、标题页和补充材料题名。对以 Supporting information 或 ORIGINAL RESEARCH / AUTHOR INFORMATION 起首且下一行是长题名的标准模板，check_titles 会检查题名是否相符。附件目录中姓名及声明不得随盲审材料发送给审稿席。每次前置结果、增删表图或重新编号后，按正文、图注、附件正文、独立表格、脚本及打包说明逐项追踪实际对应关系，不能仅验证编号是否存在。

### 原生提示复核

每条进程回执的 diagnostics 单列人工元数据检查、格式错误、声明范围、身份检查、分布提示与依赖警告。即使退出码为零也要核查 stderr。重跑旧材料时保留错误，另列修订材料及复测，不能重新标注原始回执。分布提示要区分受访者数据和方案汇总表，不由小单元格触发公开原始个体资料。

主稿采用标题在首行的匿名模板。新一轮 panel 预检将非空的 Word、PDF 标题属性与首行比较，变更时须从修订版重新导出。人工已逐项检查过的中性页眉或页脚可在绑定的 .review.json 中填写 running_text 对象，键为 word/header1.xml 等路径、值为顺序拼接的实际文字。只认可相同输入的准确匹配。作者、联系方式、批注等仍需单独检查。原有盲审回执按原规则校验。
