# Install and verify 4.5.6

Use macOS or Linux. On Windows use WSL and run Codex as the same Linux user. Native Windows lacks the POSIX file locks used here. Installation requires Python 3.11+. Use Python 3.12 and Poppler for the complete research environment.

- macOS with Homebrew: run `brew install python@3.12 poppler`.
- Ubuntu 24.04: run `sudo apt-get install python3.12 python3.12-venv poppler-utils`. For other distributions use equivalent packages. The preparation script also accepts uv for creating a Python 3.12 environment.

## Install

Download the one-click ZIP and SHA256SUMS.txt from [v4.5.6](https://github.com/lhz1076277065-netizen/research-paper-workflow/releases/tag/v4.5.6). Run the first command in the download folder and proceed only on success. Linux users can substitute sha256sum for shasum -a 256.

```sh
grep 'one-click.zip$' SHA256SUMS.txt | shasum -a 256 -c -
unzip academic-research-skills-v4.5.6-one-click.zip
cd academic-research-skills-v4.5.6
sh install.command
sh install.command --check
```

Alternatively run `git clone --branch v4.5.6 --depth 1 https://github.com/lhz1076277065-netizen/research-paper-workflow.git` and run the two install commands in the checkout. On macOS you can open install.command after reviewing it. Keep system protections enabled. Run as your regular user.

Expect `4.5.6 verified 19`. The offline installer verifies files under ~/.agents/skills. Repeating the installation leaves matching files untouched. Review conflicts before running `sh install.command --replace`. This retains the changed directories outside skill discovery. To roll back, close affected sessions, move the new directories aside and restore matching directories from the printed previous folder. Other skills remain in place. Use `python3 install.py --dest ./sandbox/skills` to try a separate target.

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
