# Install and verify 4.9.1

Use macOS or Linux. On Windows use WSL and run Codex as the same Linux user. Native Windows lacks the POSIX file locks used here. Installation requires Python 3.11+. Use Python 3.12 and Poppler for the complete research environment.

- macOS with Homebrew: run `brew install python@3.12 poppler`.
- Ubuntu 24.04: run `sudo apt-get install python3.12 python3.12-venv poppler-utils`. For other distributions use equivalent packages. The preparation script also accepts uv for creating a Python 3.12 environment.

## Install

Clone once, then run the installer from the checkout. Skip the first two commands if already in the new source tree.

```sh
git clone https://github.com/lhz1076277065-netizen/research-paper-workflow.git
cd research-paper-workflow
sh install.command
sh install.command --check
```

Expect `4.9.1 verified 19`. The offline installer verifies files under ~/.agents/skills. Repeating the installation leaves matching files untouched. Review conflicts before running `sh install.command --replace`. This retains the changed directories outside skill discovery. To roll back, close affected sessions, move the new directories aside and restore matching directories from the printed previous folder. Other skills remain in place. Use `python3 install.py --dest ./sandbox/skills` to try a separate target.

## Prepare and use

Run `sh installation/prepare.sh` from the extracted root. It installs Python packages into ~/.cache/research-workflow/native45 and checks 423 pinned files from 14 GitHub repositories under ~/.codex/academic-research-source-cache. The downloader can use an authenticated GitHub CLI as a fallback. Retry after network errors. Investigate changed files and move conflicts aside before retrying. Review external programs in isolation before running them. The executed flag is false after preparation. Particular projects may also require R, data access or compute resources.

Open a fresh Codex chat in a single paper folder and ask “$research-paper-workflow check the project status and audit citations without submitting.” In a new empty folder you can also try the following. For existing projects use status only.

```sh
PY="$HOME/.cache/research-workflow/native45/bin/python"
W="$HOME/.agents/skills/research-paper-workflow/scripts/workflow.py"
"$PY" "$W" routes
"$PY" "$W" init --full --goal "Compare means and uncertainty in two synthetic samples"
"$PY" "$W" status
```

Status stops in uninitialized folders by design. From the package root run `python3 installation/test_install.py` for a sandbox installation test. Six independent reviews require independent host sessions. Keep manuscripts, identifying data, credentials and .research-v4 evidence private. Obtain explicit permission before publication, outreach or submission.

## Continue an existing project

Installation and inspection leave manuscripts untouched. Use `python3 -B ~/.agents/skills/research-paper-workflow/scripts/workflow.py continuity --root PROJECT` to inspect evidence. Only explicitly requested work may resume. Use the original directory and preserve prior reviews. A previously authorized final check after targeted clearance uses one remaining round. See the [continuation and evidence guide](../research-paper-workflow/references/upgrade47.md).

Read-only commands and delivery manifest fields are documented in [the evidence guide](../research-paper-workflow/references/upgrade48.md).
