# -*- coding: utf-8 -*-
"""
Движок обнаружения ИИ-инструментов на Windows.

Проверяет несколько источников:
  - команды в PATH (CLI);
  - глобальные npm-пакеты;
  - pip-пакеты текущего окружения (без вызова процессов);
  - pipx-приложения;
  - winget / scoop / chocolatey списки;
  - реестр установленных программ (Uninstall);
  - ярлыки меню «Пуск»;
  - папки конфигурации и установки;
  - расширения VS Code.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from importlib import metadata as _importlib_metadata

try:
    import winreg
    HAS_WINREG = True
except Exception:  # не Windows
    winreg = None
    HAS_WINREG = False

import catalog

IS_WINDOWS = os.name == "nt"

# Максимум просматриваемых каталогов при поиске по фрагментам путей.
MAX_DIRS = 20000

# Корни и глубина для поиска папок по фрагментам имён.
_SEARCH_ROOTS = [
    ("~", 2),
    ("%LOCALAPPDATA%", 2),
    ("%LOCALAPPDATA%\\Programs", 2),
    ("%APPDATA%", 2),
    ("%PROGRAMFILES%", 2),
    ("%PROGRAMFILES(X86)%", 2),
    ("%USERPROFILE%\\Documents", 2),
    ("%USERPROFILE%\\Downloads", 2),
    ("%USERPROFILE%\\Desktop", 2),
]


def expand_path(path: str) -> str:
    """Раскрывает ~ и переменные окружения в пути."""
    if not path:
        return path
    return os.path.normpath(os.path.expandvars(os.path.expanduser(path)))


def run_capture(cmd, timeout: int = 8):
    """Запускает команду и возвращает (ok, text). Никогда не бросает исключений."""
    try:
        creationflags = 0
        if IS_WINDOWS:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        out = (proc.stdout or "").strip()
        if not out:
            out = (proc.stderr or "").strip()
        return proc.returncode == 0, out
    except Exception:
        return False, ""


def _norm(name: str) -> str:
    """Нормализует имя пакета для сравнения: нижний регистр, без -_. """
    return "".join(ch for ch in (name or "").lower() if ch not in "-_.")


# ----------------------------------------------------------------------
# Сбор фактов о системе (однократно)
# ----------------------------------------------------------------------

def collect_registry():
    """Возвращает список dict: name, publisher, version, location."""
    entries = []
    if not HAS_WINREG:
        return entries
    roots = []
    for hive, flags in (
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_CURRENT_USER, 0),
    ):
        for base in (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        ):
            try:
                roots.append((hive, base, flags))
            except Exception:
                pass

    seen = set()
    for hive, base, flags in roots:
        try:
            key = winreg.OpenKey(hive, base, 0, winreg.KEY_READ | flags)
        except Exception:
            continue
        try:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, idx)
                    idx += 1
                except OSError:
                    break
                subpath = base + "\\" + sub
                if subpath in seen:
                    continue
                seen.add(subpath)
                try:
                    subkey = winreg.OpenKey(hive, subpath, 0, winreg.KEY_READ | flags)
                except Exception:
                    continue
                try:
                    def read(name):
                        try:
                            val, _ = winreg.QueryValueEx(subkey, name)
                            return str(val).strip() if val else ""
                        except Exception:
                            return ""

                    name = read("DisplayName")
                    if not name:
                        continue
                    entries.append({
                        "name": name,
                        "publisher": read("Publisher"),
                        "version": read("DisplayVersion"),
                        "location": read("InstallLocation"),
                        "uninstall": read("UninstallString"),
                        "quiet": read("QuietUninstallString"),
                    })
                finally:
                    try:
                        subkey.Close()
                    except Exception:
                        pass
        finally:
            try:
                key.Close()
            except Exception:
                pass
    return entries


def collect_startmenu():
    """Возвращает список полных путей ярлыков (.lnk/.url) меню «Пуск»."""
    paths = []
    roots = [
        os.environ.get("APPDATA", ""),
        os.environ.get("PROGRAMDATA", ""),
    ]
    for root in roots:
        if not root:
            continue
        base = os.path.join(root, "Microsoft", "Windows", "Start Menu", "Programs")
        if not os.path.isdir(base):
            continue
        for dirpath, _dirs, files in os.walk(base):
            for fn in files:
                if fn.lower().endswith((".lnk", ".url")):
                    paths.append(os.path.join(dirpath, fn))
    return paths


def collect_path_exes():
    """Возвращает множество имён команд, доступных в PATH."""
    # Не перечисляем весь PATH; наличие конкретной команды проверяем через shutil.which.
    return None


def collect_npm():
    """Возвращает dict имя->версия глобальных npm-пакетов."""
    packages = {}
    npm = shutil.which("npm")
    if not npm:
        return packages
    ok, out = run_capture([npm, "ls", "-g", "--depth=0", "--json"], timeout=15)
    if not ok or not out:
        return packages
    try:
        data = json.loads(out)
    except Exception:
        return packages
    deps = data.get("dependencies") or {}
    for name, info in deps.items():
        if isinstance(info, dict):
            packages[name.lower()] = info.get("version", "")
    return packages


def collect_pip():
    """Возвращает dict нормализованное_имя->{'name','version'} для pip-пакетов."""
    packages = {}
    try:
        dists = _importlib_metadata.distributions()
    except Exception:
        return packages
    for dist in dists:
        try:
            name = dist.metadata.get("Name") or ""
            if name:
                packages[_norm(name)] = {"name": name, "version": dist.version}
        except Exception:
            continue
    return packages


def collect_pipx():
    """Возвращает dict имя->версия для приложений pipx."""
    apps = {}
    pipx = shutil.which("pipx")
    if not pipx:
        return apps
    ok, out = run_capture([pipx, "list", "--json"], timeout=20)
    if not ok or not out:
        return apps
    try:
        data = json.loads(out)
    except Exception:
        return apps
    for venv_name, info in (data.get("venvs") or {}).items():
        ver = ""
        meta = info.get("metadata", {})
        main_pkg = meta.get("main_package", {})
        ver = main_pkg.get("package_version", "") if isinstance(main_pkg, dict) else ""
        apps[venv_name.lower()] = ver
    return apps


def collect_winget_text():
    """Возвращает весь текст `winget list` в нижнем регистре."""
    wg = shutil.which("winget")
    if not wg:
        return ""
    ok, out = run_capture(
        [wg, "list", "--disable-interactivity"], timeout=30
    )
    if not ok:
        return ""
    return out.lower()


def collect_scoop_text():
    s = shutil.which("scoop")
    if not s:
        return ""
    ok, out = run_capture([s, "list"], timeout=20)
    return out.lower() if ok else ""


def collect_choco_text():
    c = shutil.which("choco")
    if not c:
        return ""
    ok, out = run_capture([c, "list", "--local-only"], timeout=30)
    return out.lower() if ok else ""


def collect_vscode_extensions():
    """Возвращает множество id установленных расширений VS Code."""
    ids = set()
    base = os.path.expanduser("~/.vscode/extensions")
    if not os.path.isdir(base):
        return ids
    for name in os.listdir(base):
        # Папка вида publisher.name-1.2.3
        if name.startswith("."):
            continue
        core = name.split("-")[0] if "-" in name else name
        ids.add(core.lower())
        ids.add(name.lower())
    return ids


def collect_appx():
    """Возвращает множество имён MSIX/Store-пакетов (нижний регистр)."""
    pkgs = set()
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        return pkgs
    script = "Get-AppxPackage | Select-Object -ExpandProperty Name"
    ok, out = run_capture([ps, "-NoProfile", "-Command", script], timeout=30)
    if ok and out:
        for line in out.splitlines():
            line = line.strip().lower()
            if line:
                pkgs.add(line)
    return pkgs


def collect_uv_text():
    """Возвращает текст `uv tool list` в нижнем регистре (или '')."""
    uv = shutil.which("uv")
    if not uv:
        return ""
    ok, out = run_capture([uv, "tool", "list"], timeout=20)
    return out.lower() if ok else ""


def collect_ollama_models():
    """Возвращает список dict {name, size} установленных моделей Ollama."""
    models = []
    ollama = shutil.which("ollama")
    if not ollama:
        return models
    ok, out = run_capture([ollama, "list"], timeout=20)
    if not ok or not out:
        return models
    for line in out.splitlines():
        line = line.strip()
        if not line or line.upper().startswith("NAME"):
            continue
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        m = re.search(r"\d+(?:\.\d+)?\s*(?:B|KB|MB|GB|TB)\b", line, re.IGNORECASE)
        size = m.group(0) if m else ""
        models.append({"name": name, "size": size})
    return models


def collect_dirs():
    """Собирает список каталогов (в исходном регистре) по ограниченным корням."""
    collected = []
    visited = [0]

    # Корни дисков (C:\, D:\ …) на глубине 1 — ловят папки вида C:\Fooocus.
    roots = []
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = f"{letter}:\\"
        if os.path.isdir(drive):
            roots.append((drive, 1))
    roots.extend(_SEARCH_ROOTS)

    for root_raw, depth in roots:
        root = expand_path(root_raw)
        if not root or not os.path.isdir(root):
            continue
        _walk(root, depth, collected, visited)
    return collected


def _walk(root, depth, collected, counter):
    counter[0] += 1
    if counter[0] > MAX_DIRS:
        return
    try:
        entries = list(os.scandir(root))
    except Exception:
        return
    for entry in entries:
        try:
            if not entry.is_dir(follow_symlinks=False):
                continue
        except Exception:
            continue
        collected.append(entry.path)
        if depth > 1:
            _walk(entry.path, depth - 1, collected, counter)


# ----------------------------------------------------------------------
# Версия CLI-инструмента
# ----------------------------------------------------------------------

def _detect_version(exe_cmd: str, version_cmds):
    """Пытается получить версию CLI-инструмента."""
    if not version_cmds:
        return ""
    for args in version_cmds:
        ok, out = run_capture([exe_cmd] + list(args), timeout=8)
        if ok and out:
            first = out.splitlines()[0].strip()
            if len(first) > 80:
                first = first[:80] + "…"
            return first
    return ""


# ----------------------------------------------------------------------
# Основная проверка инструмента
# ----------------------------------------------------------------------

def _match_substrings(haystack_lower: str, needles):
    if not haystack_lower or not needles:
        return None
    for needle in needles:
        if needle and needle.lower() in haystack_lower:
            return needle
    return None


def check_tool(tool, facts):
    """
    Проверяет один инструмент по собранным фактам.
    Возвращает dict: name, vendor, kind, category, found, version, evidence, note.
    """
    evidence = []
    found = False
    version = ""

    # 1. Команды в PATH
    exe_path = None
    exe_name = None
    for exe in tool.get("exes") or []:
        p = shutil.which(exe)
        if p:
            exe_path = p
            exe_name = exe
            break

    if exe_path:
        confirm = tool.get("confirm_cmd") or []
        if confirm:
            ok, _ = run_capture([exe_path] + list(confirm), timeout=10)
            if ok:
                found = True
                evidence.append(f"команда в PATH: {exe_name}")
            else:
                evidence.append(
                    f"{exe_name} найден, но расширение {' '.join(confirm)} не установлено"
                )
        else:
            found = True
            evidence.append(f"команда в PATH: {exe_name}")

    # 2. npm
    npm_pkgs = facts["npm"]
    for pkg in tool.get("npm") or []:
        if pkg.lower() in npm_pkgs:
            found = True
            ver = npm_pkgs[pkg.lower()]
            evidence.append(f"npm-пакет: {pkg}" + (f" ({ver})" if ver else ""))
            if not version and ver:
                version = ver
            break

    # 3. pip
    pip_pkgs = facts["pip"]
    for pkg in tool.get("pip") or []:
        info = pip_pkgs.get(_norm(pkg))
        if info:
            found = True
            ver = info["version"]
            evidence.append(f"pip-пакет: {pkg}" + (f" ({ver})" if ver else ""))
            if not version and ver:
                version = ver
            break

    # 4. pipx
    pipx_apps = facts["pipx"]
    for app in tool.get("pipx") or []:
        if app.lower() in pipx_apps:
            found = True
            ver = pipx_apps[app.lower()]
            evidence.append(f"pipx: {app}" + (f" ({ver})" if ver else ""))
            if not version and ver:
                version = ver
            break

    # 5. winget
    m = _match_substrings(facts["winget"], tool.get("winget"))
    if m:
        found = True
        evidence.append(f"winget: {m}")

    # 6. scoop
    m = _match_substrings(facts["scoop"], tool.get("scoop"))
    if m:
        found = True
        evidence.append(f"scoop: {m}")

    # 7. choco
    m = _match_substrings(facts["choco"], tool.get("choco"))
    if m:
        found = True
        evidence.append(f"chocolatey: {m}")

    # 7.5 uv-инструменты
    m = _match_substrings(facts.get("uv", ""), tool.get("exes"))
    if m:
        found = True
        evidence.append(f"uv tool: {m}")

    # 8. Реестр установленных программ
    registry_entry = None
    for needle in tool.get("registry") or []:
        for ent in facts["registry"]:
            if needle.lower() in ent["name"].lower():
                found = True
                registry_entry = ent
                loc = ent["version"] or ent["publisher"] or ent["location"]
                evidence.append(f"реестр: {ent['name']}" + (f" ({loc})" if loc else ""))
                if not version and ent["version"]:
                    version = ent["version"]
                break
        else:
            continue
        break

    # 9. Ярлыки меню «Пуск»
    for needle in tool.get("startmenu") or []:
        for path in facts["startmenu"]:
            stem = os.path.splitext(os.path.basename(path))[0]
            if needle.lower() in stem.lower():
                found = True
                evidence.append(f"ярлык: {stem}")
                break
        else:
            continue
        break

    # 10. Папки конфигурации
    for cfg in tool.get("config_dirs") or []:
        p = expand_path(cfg)
        if p and os.path.exists(p):
            found = True
            evidence.append(f"папка конфигурации: {p}")
            break

    # 11. Папки установки (существующие пути или фрагменты имён)
    dirs = facts["dirs"]
    for frag in tool.get("install_dirs") or []:
        expanded = expand_path(frag)
        if expanded and os.path.exists(expanded):
            found = True
            evidence.append(f"папка установки: {expanded}")
            break
        # фрагмент имени каталога
        frag_l = frag.lower().lstrip("\\/")
        hit = None
        for d in dirs:
            if frag_l and frag_l in d.lower():
                hit = d
                break
        if hit:
            found = True
            evidence.append(f"каталог: {hit}")
            break

    # 12. Расширения VS Code
    for ext in tool.get("vscode_ext") or []:
        if ext.lower() in facts["vscode_ext"]:
            found = True
            evidence.append(f"расширение VS Code: {ext}")
            break

    # 13. MSIX/Store-приложения
    for pkg in tool.get("appx") or []:
        if pkg.lower() in facts["appx"]:
            found = True
            evidence.append(f"Store-приложение: {pkg}")
            break

    # Определение версии CLI
    if found and exe_path and not version and tool.get("version_cmd"):
        version = _detect_version(exe_path, tool["version_cmd"])

    return {
        "name": tool["name"],
        "vendor": tool.get("vendor", ""),
        "kind": tool.get("kind", "both"),
        "category": tool.get("category", ""),
        "found": found,
        "version": version,
        "evidence": evidence,
        "note": tool.get("note", ""),
        "registry_entry": registry_entry,
    }


# ----------------------------------------------------------------------
# Полный скан
# ----------------------------------------------------------------------

def collect_facts(progress=None):
    """Собирает все факты о системе. progress(msg, frac) — необязательный колбэк."""
    def step(msg, frac):
        if progress:
            progress(msg, frac)

    step("Сбор реестра установленных программ…", 0.03)
    registry = collect_registry()

    step("Сбор ярлыков меню «Пуск»…", 0.12)
    startmenu = collect_startmenu()

    step("Глобальные npm-пакеты…", 0.18)
    npm = collect_npm()

    step("pip-пакеты окружения…", 0.26)
    pip = collect_pip()

    step("Приложения pipx…", 0.32)
    pipx = collect_pipx()

    step("winget / scoop / chocolatey…", 0.40)
    winget = collect_winget_text()
    scoop = collect_scoop_text()
    choco = collect_choco_text()

    step("uv-инструменты…", 0.44)
    uv = collect_uv_text()

    step("Модели Ollama…", 0.48)
    ollama_models = collect_ollama_models()

    step("Расширения VS Code…", 0.55)
    vscode_ext = collect_vscode_extensions()

    step("MSIX/Store-приложения…", 0.60)
    appx = collect_appx()

    step("Поиск каталогов установки…", 0.68)
    dirs = collect_dirs()

    return {
        "registry": registry,
        "startmenu": startmenu,
        "npm": npm,
        "pip": pip,
        "pipx": pipx,
        "winget": winget,
        "scoop": scoop,
        "choco": choco,
        "uv": uv,
        "ollama_models": ollama_models,
        "vscode_ext": vscode_ext,
        "appx": appx,
        "dirs": dirs,
    }


def scan(progress=None, progress_tool=None):
    """
    Выполняет полное сканирование.
    progress(msg, frac) — общий прогресс сбора.
    progress_tool(i, total, name) — прогресс по инструментам (необязательно).
    Возвращает (results, facts).
    """
    facts = collect_facts(progress)

    tools = catalog.get_tools()
    models = facts.get("ollama_models", [])
    total = len(tools) + len(models)

    results = []
    idx = 0
    for tool in tools:
        if progress_tool:
            progress_tool(idx, total, tool["name"])
            idx += 1
        results.append(check_tool(tool, facts))

    # Синтетические записи: локальные модели Ollama
    for m in models:
        if progress_tool:
            progress_tool(idx, total, f"модель Ollama: {m['name']}")
            idx += 1
        results.append({
            "name": f"Ollama: {m['name']}",
            "vendor": "Ollama",
            "kind": "cli",
            "category": "models",
            "found": True,
            "version": m.get("size", ""),
            "evidence": ["локальная модель Ollama"],
            "note": "",
            "registry_entry": None,
            "ollama_model": m["name"],
        })

    return results, facts


def found_results(results):
    """Возвращает только найденные инструменты."""
    return [r for r in results if r["found"]]
