# 4.5.6 安装、升级与验证

## 1. 准备

在 macOS 或 Linux 运行。Windows 使用 WSL，Codex 和 Skill 必须在同一 Linux 用户环境中。原生 PowerShell 缺少工作流所用的 POSIX 文件锁。离线安装需要 Python 3.11 或更高版本，完整科研环境建议 Python 3.12。无需管理员权限运行安装脚本。

- macOS 已有 Homebrew 时运行 `brew install python@3.12 poppler`。
- Ubuntu 24.04 可运行 `sudo apt-get install python3.12 python3.12-venv poppler-utils`。其他发行版请使用对应软件包。若只有其他版本的 Python，可用 uv 创建 3.12 环境。

## 2. 下载和安装

从 [v4.5.6](https://github.com/lhz1076277065-netizen/research-paper-workflow/releases/tag/v4.5.6) 下载一键 ZIP 和 SHA256SUMS.txt。在下载目录运行以下命令。Linux 可将 shasum -a 256 换为 sha256sum。

```sh
grep 'one-click.zip$' SHA256SUMS.txt | shasum -a 256 -c -
unzip academic-research-skills-v4.5.6-one-click.zip
cd academic-research-skills-v4.5.6
sh install.command
sh install.command --check
```

确认校验成功后再解压。macOS 也可打开解压后的 install.command。若系统拦截，先核对校验值并检查脚本，再从终端运行。不要关闭系统安全功能。也可执行 `git clone --branch v4.5.6 --depth 1 https://github.com/lhz1076277065-netizen/research-paper-workflow.git`，进入仓库根目录执行同样的安装和校验命令。

看到 `4.5.6 verified 19` 表示 19 个目录与发行清单一致。目标为 ~/.agents/skills。相同版本重复运行不改文件。已有不同内容时先停止，查看差异后可用 `sh install.command --replace`，旧文件保存在输出的 previous 路径。恢复时退出相关会话，将新目录移开后将 previous 中的同名目录移回。其他 Skill 不受影响。自定义演练可用 `python3 install.py --dest ./sandbox/skills`。

## 3. 准备外部程序

```sh
sh installation/prepare.sh
```

本步骤联网安装 Python 依赖，生成或复用 ~/.cache/research-workflow/native45 环境，并从 14 个 GitHub 仓库获取 423 个固定文件到 ~/.codex/academic-research-source-cache。核验 Git blob 后才使用。访问受限时可配置 GitHub CLI 进行公开仓库读取。网络中断时重新执行即可。校验不符时保留原文件，检查异常，移开冲突文件后重试。外部程序需要本机权限，请在隔离环境中检查其来源。输出的 executed 为 false 表示完成准备，尚未实际进行研究。具体课题可能另需 R、数据权限或算力。

## 4. 启用和测试

新开 Codex 会话，进入单篇论文文件夹。输入「$research-paper-workflow 先检查本项目状态，再按现有证据核验引用。不要投稿。」可先在新建的空目录运行以下命令。已有项目只用 status。

```sh
PY="$HOME/.cache/research-workflow/native45/bin/python"
W="$HOME/.agents/skills/research-paper-workflow/scripts/workflow.py"
"$PY" "$W" routes
"$PY" "$W" init --full --goal "比较两组模拟数据的均值及不确定性"
"$PY" "$W" status
```

未初始化时 status 提示项目未启用是预期保护。运行 `python3 installation/test_install.py` 可在临时目录验证安装与升级。六席盲审需要宿主提供独立会话。未公开稿件、个人资料、密钥、原始受限数据和 .research-v4 目录应留在私有项目内。数据发布、联系编辑和投稿需另有明确授权。
