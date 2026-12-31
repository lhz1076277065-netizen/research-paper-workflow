# Academic Research Skills · 4.9.2

[中文安装与使用](installation/README.zh-CN.md) · [English installation guide](installation/README.md)

A Codex research workflow with one coordinator and 18 specialist skills. The suite covers topic selection, study design, data checks, analysis, manuscript writing, independent review and submission preparation. It records source revisions, program runs and evidence for claims. Six independent reviewers require a host with independent sessions. Completion of technical checks does not certify scientific validity or authorize submission.

总控与 18 个专业 Skill 共同完成选题、研究设计、数据分析、论文写作、独立审稿和投稿准备。V4.7.0 加入[设计预审、按需续作和同版终稿验收](research-paper-workflow/references/upgrade47.md)，按证据复用计算，逐处比对关键主张。既有项目应在原目录续作，作者责任、伦理审批及对外操作须据实处理。

## 4.9.2 · 同版学术审查与中断恢复

[复审、核引与中断恢复](research-paper-workflow/references/upgrade49.md)支持直接核对编号制 Word 稿件、按原授权追加复审、检查缺席原因及单席恢复。独立列出学术判定、正式审稿意见、作者责任和投稿条件。升级前先让进行中的任务使用原版完成本轮。

新版提供 `blind-revision`，限本人明确授权对实质修订后的稿件追加独立整稿盲审。命令默认只读，沿用原项目计数，保留全部历史。只有作者事项时不再派发。学术结论不能替代旧问题签回或作者确认。

Use `blind-revision` only for explicitly authorized independent review of a substantive revision. Preview first. Every additional panel is linked to its predecessor and counts against the same project history.

The academic verdict can precede a separate submission or author conditions section.

Use the original project and frozen review chain. A targeted review cannot clear the whole manuscript. An academic-only review never authorizes delivery or submission. Interrupted seats require explicit recovery with the original inputs. The numbered-reference parser binds citations to their position in the actual manuscript.

## 4.8.0 · 交付与审计

[仓库审计、图件用途与终稿匹配](research-paper-workflow/references/upgrade48.md)支持离线核查专业步骤与压缩包。区分历史回执、当前证据、独立审稿和平台放行。

## 4.7.0 · 适用范围与终稿验收

[只读查询](research-paper-workflow/references/review-status.md)不启动任务。研究设计和列映射按项目确定。每篇一次首审，默认最多两轮复审。定向复审只核销指定问题。需要整稿验收时按[审稿协议](research-paper-workflow/references/autonomy.md)使用 `--final-scope`，不追加额度。作者确认及投稿授权单独处理。

Run `continuity` for a read-only inventory. The workflow checks pilot evidence before analysis, reuses verified deterministic runs, and compares declared claims with the frozen files. Use `review-status` for offline reporting. Each paper has one blind panel and by default at most two follow-up rounds. Only use `--final-scope` when whole-manuscript acceptance is requested. It consumes an existing follow-up round and requires six independent checks of the same revision. No result authorizes submission.

## 4.8.0 · Evidence checks / 验收变更

[Repository and review audit](academic-research-skills/docs/upgrade48.md) ties reviewer decisions and repository receipts to the delivered files. A later verified online citation check can resolve gaps in an earlier offline check of the same manuscript. Contradictory evidence still blocks clearance. The delivery report retains both receipts.

[仓库审计与审稿衔接](academic-research-skills/docs/upgrade48.md)把实际调用记录、六席意见和交付文件逐项对应。[核引复查规则](academic-research-skills/docs/offline-citation-recheck.md)允许后续完整联网核验补足同稿离线缺证，保留两次回执。原文不支持、关键判断变化或引用遗漏仍须处理。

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
