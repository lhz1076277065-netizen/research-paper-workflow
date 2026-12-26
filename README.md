# Academic Research Skills · 4.5.6

[中文安装与使用](installation/README.zh-CN.md) · [English installation guide](installation/README.md) · [Release files](https://github.com/lhz1076277065-netizen/research-paper-workflow/releases/tag/v4.5.6)

A Codex research workflow with one coordinator and 18 specialist skills. The suite covers topic selection, study design, data checks, analysis, manuscript writing, independent review and submission preparation. It records source revisions, program runs and evidence for claims. Six independent reviewers require a host with independent sessions. Completion of technical checks does not certify scientific validity or authorize submission.

总控与 18 个专业 Skill 共同完成选题、研究设计、数据分析、论文写作、独立审稿和投稿准备。V4.5.6 增强了文稿标题、页眉身份信息、PDF 元数据与工具警告检查。既有项目应在原目录续作，作者责任、伦理审批及对外操作须据实处理。

## Quick start · 快速安装

Download and extract the one-click ZIP from the release. From its root, run the following on macOS or Linux. Windows users should use WSL with Codex running inside the same Linux environment.

下载正式版一键包，校验并解压。进入解压目录，依次运行下列命令。第一步离线安装，第二步核对，第三步联网准备科研工具。

```sh
sh install.command
sh install.command --check
sh installation/prepare.sh
```

Start a new Codex conversation in a dedicated research folder and invoke `$research-paper-workflow`. Use Python 3.12 and Poppler for the full workflow. See the guides before upgrading or using unpublished material.

[Workflow](academic-research-skills/docs/autonomy.md) · [Native programs](academic-research-skills/docs/native-first.md) · [Citation and journal checks](academic-research-skills/docs/publication-check.md) · [Third-party notices](academic-research-skills/release/THIRD-PARTY-NOTICES)
