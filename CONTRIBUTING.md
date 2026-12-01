# Contributing to AI Tool Scanner

Thanks for your interest in contributing! 🎉

This is a small Windows tool with **no third-party dependencies** — it uses only the
Python standard library (Tkinter for the GUI).

## Getting started

1. Install [Python 3.9+](https://www.python.org/).
2. Clone and run:

   ```bat
   git clone https://github.com/PowerBob123/ai-tool-scanner.git
   cd ai-tool-scanner
   python main.py
   ```

## Project layout

| File | Purpose |
|------|---------|
| `main.py` | GUI (Tkinter) |
| `scanner.py` | Detection engine |
| `uninstall.py` | Safe uninstall + Recycle Bin + size |
| `catalog.py` | Tool catalog and detection rules |

## Adding a new tool

All detection rules live in [`catalog.py`](catalog.py). Add an entry to the `TOOLS`
list — the tool is then picked up automatically by both the scanner and the uninstaller:

```python
{
    "name": "My Tool",
    "vendor": "Vendor",
    "kind": "cli",                 # 'gui' | 'cli' | 'both'
    "category": "coding",          # key from CATEGORIES
    "exes": ["mytool", "mytool.exe"],
    "npm": ["my-tool"],            # npm package
    "pip": ["mytool"],             # pip package
    "pipx": ["mytool"],            # pipx app (optional)
    "winget": ["Vendor.MyTool"],
    "scoop": [],                   # scoop package (optional)
    "choco": [],                   # chocolatey package (optional)
    "registry": ["My Tool"],       # DisplayName substring in the registry
    "startmenu": ["My Tool"],      # Start Menu shortcut substring
    "config_dirs": ["~/.mytool"],  # config/cache folders
    "install_dirs": ["%LOCALAPPDATA%\\Programs\\MyTool"],
    "vscode_ext": [],              # VS Code extension ids
    "appx": [],                    # MSIX/Store package names
    "confirm_cmd": [],             # optional args to confirm (see gh copilot)
    "version_cmd": [["--version"]],
    "note": "",                    # optional note
}
```

Extra "junk" folders for cleanup go into the `EXTRA_CLEANUP` dict of the same file.

After changing `catalog.py`, regenerate the remote catalog and bump `CATALOG_VERSION`:

```bat
python -c "import catalog; open('catalog.json','w',encoding='utf-8').write(catalog.to_json())"
```

## Testing

Run the test suite (no dependencies required):

```bat
python -m unittest discover -s tests -v
```

## Guidelines

- Follow **PEP 8**; files are UTF-8. Russian comments are fine.
- Keep the code dependency-free — do not add third-party imports.
- Deleting logic must stay safe: validate paths with `is_safe_to_delete`, prefer the
  Recycle Bin, and never auto-delete without confirmation.
- Test locally with `python main.py` before opening a pull request.

## Submitting changes

1. Fork the repository.
2. Create a branch (`git checkout -b feature/your-change`).
3. Commit your changes with a clear message.
4. Push and open a **pull request** against `main`.

Bug reports and feature requests are welcome in
[Issues](https://github.com/PowerBob123/ai-tool-scanner/issues).
