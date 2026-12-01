# 🤖 AI Tool Scanner

**A Windows tool that finds installed AI software** — desktop apps and CLI tools
(Codex, Gemini CLI, Claude Code, Qwen, Ollama, Cursor, ChatGPT and ~60 more),
shows them in a clean interface, and can **safely uninstall** them together with
their leftovers (config, cache, shortcuts).

> Русская версия: [README.ru.md](README.ru.md)

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/Windows-10%2F11-0078D6?logo=windows&logoColor=white)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](#)
[![GitHub stars](https://img.shields.io/github/stars/PowerBob123/ai-tool-scanner?style=social)](https://github.com/PowerBob123/ai-tool-scanner)

![AI Tool Scanner](docs/banner.png)

## ✨ Features

- 🔍 Detects **~60 known AI tools**: coding agents, local model runners, AI-powered
  editors, desktop chat apps, image generators, cloud CLIs and SDKs.
- 🧭 **8 detection sources**: `PATH`, npm, pip/pipx, `winget`/`scoop`/`chocolatey`,
  the Windows uninstall registry, Start Menu shortcuts, MSIX/Store apps and
  VS Code extensions.
- 🧠 Detects **local Ollama models** (`ollama list`) and can remove them with `ollama rm`.
- 🔄 **Auto-updating catalog** — the tool list is fetched from the repo, so new tools appear without reinstalling.
- 🏷️ Reads CLI tool versions.
- 🔎 Filter, sorting, a "found only" mode, and a **size** column.
- 🖱️ **Double-click a tool** for a detail card: evidence, version, size, and the exact uninstall plan.
- 🧹 **Safe uninstall** with a preview, disk-usage estimate, and moving leftovers
  to the Recycle Bin.
- 📄 Exports reports to **TXT**, **JSON** and **HTML**.
- 💻 **CLI mode** for automation: `python main.py --cli --json`.

## 🚀 Quick start

Only **Python 3.9+** is required — no third-party libraries (pure standard library).

```bat
git clone https://github.com/PowerBob123/ai-tool-scanner.git
cd ai-tool-scanner
python main.py
```

Or double-click `run.bat`.

### Command line

```bat
python main.py --cli             # text report
python main.py --cli --json      # JSON report
python main.py --cli --found-only
```

## 🔎 How detection works

For every tool in the [catalog](catalog.py), these sources are checked:

| Source | What is looked up |
|--------|-------------------|
| `PATH` | commands (`codex`, `gemini`, `claude`, `ollama`…) |
| npm / pip / pipx | global packages (`@openai/codex`, `vllm`, `aider-chat`…) |
| `winget` / `scoop` / `chocolatey` | installed packages |
| Registry (`Uninstall`) | GUI apps (Cursor, Windsurf, LM Studio…) |
| Start Menu | `.lnk` / `.url` shortcuts |
| `Get-AppxPackage` | Store apps (ChatGPT, Microsoft Copilot) |
| Folders | config/cache (`~/.codex`, `~/.ollama`…) |
| VS Code extensions | Copilot, Cline, Roo Code |

## 🧹 Safe uninstall

1. Run a scan.
2. Select one or more found tools (**Ctrl+click** for multiple).
3. Click **"Удалить…"** — a preview shows which commands will run (official
   uninstaller, `npm uninstall`, `pip uninstall`, …), which folders/shortcuts
   will be removed, and how much space they take.
4. Choose **"Move to Recycle Bin"** (recommended) or **"Delete permanently"**.

**Why it is safe:**

- official removal tools are used first (registry uninstaller, package managers,
  `code --uninstall-extension`, `Remove-AppxPackage`);
- folders and shortcuts are moved to the **Recycle Bin** by default (recoverable);
- every path is validated: the app never deletes a drive root, your user profile,
  system folders, or itself;
- nothing is removed without an explicit confirmation.

## 📁 Structure

| File | Purpose |
|------|---------|
| [`main.py`](main.py) | GUI (Tkinter) + CLI mode |
| [`scanner.py`](scanner.py) | Detection engine |
| [`uninstall.py`](uninstall.py) | Safe uninstall + Recycle Bin + size |
| [`updater.py`](updater.py) | Auto-updating catalog |
| [`catalog.py`](catalog.py) | Built-in tool catalog and detection rules |
| [`catalog.json`](catalog.json) | Remote catalog (fetched by the app) |
| [`run.bat`](run.bat) | One-click launcher |
| [`tests/`](tests) | Unit tests |
| [`assets/`](assets) | Icons |
| [`packaging/`](packaging) | Scoop / Chocolatey / winget manifests |
| [`docs/banner.png`](docs/banner.png) | Banner |

## ➕ Add your own tool

Add an entry to the `TOOLS` list in [`catalog.py`](catalog.py):

```python
{
    "name": "My Tool",
    "vendor": "Vendor",
    "kind": "cli",                 # 'gui' | 'cli' | 'both'
    "category": "coding",          # key from CATEGORIES
    "exes": ["mytool", "mytool.exe"],
    "npm": ["my-tool"],            # npm package
    "pip": ["mytool"],             # pip package
    "winget": ["Vendor.MyTool"],
    "registry": ["My Tool"],       # DisplayName substring in the registry
    "config_dirs": ["~/.mytool"],
    "install_dirs": ["%LOCALAPPDATA%\\Programs\\MyTool"],
    "vscode_ext": [],
    "appx": [],                    # MSIX package name
    "version_cmd": [["--version"]],
}
```

Extra "junk" folders are listed in the `EXTRA_CLEANUP` dict of the same file.

## 📄 License

[MIT](LICENSE) © 2026 PowerBob123
