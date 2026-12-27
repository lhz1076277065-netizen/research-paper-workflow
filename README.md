# Academic Research Skills · 4.6.1

[中文安装与使用](installation/README.zh-CN.md) · [English installation guide](installation/README.md)

A Codex research workflow with one coordinator and 18 specialist skills. The suite covers topic selection, study design, data checks, analysis, manuscript writing, independent review and submission preparation. It records source revisions, program runs and evidence for claims. Six independent reviewers require a host with independent sessions. Completion of technical checks does not certify scientific validity or authorize submission.

总控与 18 个专业 Skill 共同完成选题、研究设计、数据分析、论文写作、独立审稿和投稿准备。V4.6.1 增加了实验反证、复审逐项核销、材料分流及同版核引检查。既有项目应在原目录续作，作者责任、伦理审批及对外操作须据实处理。

## 4.6.1 · 只读核查与审稿限额

查询已有审稿记录可用 [review-status](research-paper-workflow/references/review-status.md)。按项目区分已交卷、已冻结、缺席、换稿和定向复审。每篇默认一次完整盲审、最多两轮定向复审。需作者据实确认的事项单列，不能代签。旧项目不重启。

Use `review-status` for offline reporting. It checks existing reports, logs and manuscript hashes without launching reviewers. New reviews are limited to one full panel and at most two targeted rounds per paper. No result permits submission.

## Quick start · 快速安装

From this source tree, run the following on macOS or Linux. Windows users should use WSL with Codex running inside the same Linux environment.

进入本地源码根目录，依次运行下列命令。第一步离线安装，第二步核对，第三步联网准备科研工具。

```sh
sh install.command
sh install.command --check
sh installation/prepare.sh
```

Start a new Codex conversation in a dedicated research folder and invoke `$research-paper-workflow`. Use Python 3.12 and Poppler for the full workflow. See the guides before upgrading or using unpublished material.

[Workflow](academic-research-skills/docs/autonomy.md) · [Native programs](academic-research-skills/docs/native-first.md) · [Citation and journal checks](academic-research-skills/docs/publication-check.md) · [Third-party notices](academic-research-skills/release/THIRD-PARTY-NOTICES)

[4.6 evidence and acceptance protocol · 验收协议](research-paper-workflow/references/verification46.md)
