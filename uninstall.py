# -*- coding: utf-8 -*-
"""
Безопасное удаление ИИ-инструментов.

Порядок удаления (от самого безопасного к рискованному):
  1) штатный деинсталлятор из реестра (UninstallString / QuietUninstallString);
  2) менеджер пакетов: npm / pip / pipx / scoop / chocolatey / winget / appx;
  3) расширения VS Code (code --uninstall-extension);
  4) остатки папок (конфигурация, кэш, установка) — по умолчанию в Корзину.

Безопасность:
  - пути перед удалением проходят проверку (не корень диска, не профиль пользователя,
    не системные папки, не папка самой программы);
  - удаление папок по умолчанию выполняется в Корзину (восстановимо);
  - ничего не удаляется без явного подтверждения пользователя.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import shlex
import shutil
import subprocess
import sys

import catalog
from scanner import expand_path, run_capture

# --- Флаги SHFileOperationW -------------------------------------------
FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040          # переместить в Корзину
FOF_NOERRORUI = 0x0400


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.wintypes.HWND),
        ("wFunc", ctypes.c_uint),
        ("pFrom", ctypes.c_wchar_p),
        ("pTo", ctypes.c_wchar_p),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", ctypes.c_bool),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", ctypes.c_wchar_p),
    ]


def _norm(name: str) -> str:
    return "".join(ch for ch in (name or "").lower() if ch not in "-_.")


def _protected_roots():
    roots = set()
    for var in (
        "USERPROFILE", "LOCALAPPDATA", "APPDATA",
        "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA",
        "WINDIR", "SystemDrive", "HOMEDRIVE", "HOMEPATH", "TEMP", "TMP",
    ):
        v = os.environ.get(var)
        if v:
            roots.add(os.path.normpath(v).rstrip("\\/").lower())
    home = os.path.expanduser("~")
    roots.add(os.path.normpath(home).rstrip("\\/").lower())
    for d in ("Documents", "Desktop", "Downloads", "Pictures", "Videos", "Music"):
        p = os.path.join(home, d)
        roots.add(os.path.normpath(p).rstrip("\\/").lower())
    return roots


_PROTECTED = _protected_roots()
_HERE = os.path.abspath(os.path.dirname(__file__)).rstrip("\\/").lower()


def is_safe_to_delete(path) -> bool:
    """Проверяет, что путь допустимо удалять. Не меняет файловую систему."""
    if not path:
        return False
    try:
        p = os.path.abspath(path)
    except Exception:
        return False
    n = os.path.normpath(p).rstrip("\\/")
    low = n.lower()
    if len(n) <= 3:
        return False
    if low in _PROTECTED:
        return False
    if low == _HERE or low.startswith(_HERE + "\\"):
        return False
    return True


def recycle(path):
    """Перемещает файл/папку в Корзину. Возвращает (ok, код)."""
    if not os.path.exists(path):
        return True, 0
    buf = ctypes.create_unicode_buffer(os.path.abspath(path) + "\0")
    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.cast(buf, ctypes.c_wchar_p)
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None
    try:
        res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    return (res == 0 and not op.fAnyOperationsAborted), res


def permanent_delete(path):
    """Безвозвратно удаляет файл или папку."""
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


def path_size(path):
    """Размер файла или папки в байтах (ограниченный обход, без чтения содержимого)."""
    try:
        if os.path.isfile(path):
            return os.path.getsize(path)
        total = 0
        count = 0
        for dirpath, _dirs, files in os.walk(path):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(dirpath, f))
                except OSError:
                    pass
                count += 1
                if count > 500000:  # защита от очень больших деревьев
                    return total
        return total
    except OSError:
        return 0


def human_size(n):
    """Человекочитаемый размер."""
    n = float(n or 0)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if n < 1024.0 or unit == "ТБ":
            return f"{n:.0f} {unit}" if unit == "Б" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} ТБ"


def _run_interactive(cmd):
    """Запускает интерактивный деинсталлятор (UI виден пользователю)."""
    try:
        proc = subprocess.run(cmd)
        return proc.returncode == 0, f"код завершения {proc.returncode}"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def _split_cmd(s):
    """Разбирает командную строку деинсталлятора на аргументы."""
    if not s:
        return []
    try:
        return shlex.split(s, posix=False)
    except Exception:
        return s.split()


def _tool_by_name(name):
    for t in catalog.get_tools():
        if t["name"] == name:
            return t
    return None


# ----------------------------------------------------------------------
# План удаления
# ----------------------------------------------------------------------

def build_plan(result, facts):
    """
    Строит план удаления для одного найденного инструмента.
    result — результат check_tool, facts — собранные факты.
    Возвращает dict: methods (команды), paths (папки), warnings (текст).
    """
    tool = _tool_by_name(result.get("name", ""))
    methods = []
    paths = []
    warnings = []

    # Локальная модель Ollama — отдельная ветка
    model = result.get("ollama_model")
    if model:
        methods.append({"label": f"ollama rm {model}", "command": ["ollama", "rm", model]})
        return {"methods": methods, "paths": paths, "warnings": warnings}

    if tool is None:
        return {"methods": methods, "paths": paths, "warnings": ["инструмент не найден в каталоге"]}

    # 1. Штатный деинсталлятор из реестра
    reg = result.get("registry_entry") or {}
    cmd_str = reg.get("quiet") or reg.get("uninstall")
    if cmd_str:
        methods.append({
            "label": f"Штатный деинсталлятор: {tool['name']}",
            "command": _split_cmd(cmd_str),
            "interactive": True,
        })
    elif reg.get("name"):
        warnings.append(f"{tool['name']}: запись в реестре есть, но команды удаления не найдено")

    # 2. Менеджеры пакетов
    npm = facts.get("npm", {})
    for pkg in tool.get("npm") or []:
        if pkg.lower() in npm:
            methods.append({
                "label": f"npm uninstall -g {pkg}",
                "command": ["npm", "uninstall", "-g", pkg],
            })

    pip = facts.get("pip", {})
    for pkg in tool.get("pip") or []:
        info = pip.get(_norm(pkg))
        if info:
            methods.append({
                "label": f"pip uninstall {info['name']}",
                "command": [sys.executable, "-m", "pip", "uninstall", "-y", info["name"]],
            })

    pipx = facts.get("pipx", {})
    for app in tool.get("pipx") or []:
        if app.lower() in pipx:
            methods.append({
                "label": f"pipx uninstall {app}",
                "command": ["pipx", "uninstall", app],
            })

    uv_text = facts.get("uv", "")
    for exe in tool.get("exes") or []:
        if exe and exe.lower() in uv_text:
            methods.append({
                "label": f"uv tool uninstall {exe}",
                "command": ["uv", "tool", "uninstall", exe],
            })
            break

    scoop = facts.get("scoop", "")
    for app in tool.get("scoop") or []:
        if app.lower() in scoop:
            methods.append({"label": f"scoop uninstall {app}", "command": ["scoop", "uninstall", app]})

    choco = facts.get("choco", "")
    for app in tool.get("choco") or []:
        if app.lower() in choco:
            methods.append({"label": f"choco uninstall {app}", "command": ["choco", "uninstall", "-y", app]})

    appx = facts.get("appx", set())
    for pkg in tool.get("appx") or []:
        if pkg.lower() in appx:
            methods.append({
                "label": f"Удалить Store-приложение {pkg}",
                "command": [
                    "powershell", "-NoProfile", "-Command",
                    f"Get-AppxPackage {pkg} | Remove-AppxPackage",
                ],
            })

    # 3. Расширения VS Code
    vscode_ext = facts.get("vscode_ext", set())
    code_cmd = shutil.which("code") or shutil.which("code.cmd")
    for ext in tool.get("vscode_ext") or []:
        if ext.lower() in vscode_ext:
            if code_cmd:
                methods.append({
                    "label": f"Удалить расширение VS Code {ext}",
                    "command": [code_cmd, "--uninstall-extension", ext],
                })
            else:
                warnings.append(f"расширение VS Code {ext}: установлен, но команда code не найдена")

    # 4. Папки: конфигурация, кэш, установка, ярлыки
    seen = set()

    def add_path(p, label):
        if not p or not os.path.exists(p):
            return
        key = os.path.normpath(p).lower()
        if key in seen:
            return
        seen.add(key)
        if is_safe_to_delete(p):
            paths.append({"path": p, "label": label})
        else:
            warnings.append(f"путь пропущен (небезопасный): {p}")

    for cfg in tool.get("config_dirs") or []:
        add_path(expand_path(cfg), "конфигурация/кэш")

    for frag in tool.get("install_dirs") or []:
        p = expand_path(frag)
        if p and os.path.exists(p):
            add_path(p, "установка")
            continue
        # фрагмент имени каталога — ищем в собранных каталогах
        frag_l = frag.lower().lstrip("\\/")
        for d in facts.get("dirs", []):
            if frag_l and frag_l in d.lower():
                add_path(d, "установка")
                break

    for extra in catalog.get_extra_cleanup().get(tool.get("name", ""), []):
        add_path(expand_path(extra), "кэш/данные")

    for needle in tool.get("startmenu") or []:
        for path in facts.get("startmenu", []):
            stem = os.path.splitext(os.path.basename(path))[0]
            if needle.lower() in stem.lower():
                add_path(path, "ярлык")
                break

    return {"methods": methods, "paths": paths, "warnings": warnings}


# ----------------------------------------------------------------------
# Выполнение
# ----------------------------------------------------------------------

def execute_plan(plan, permanent=False, progress=None, cancel=None):
    """
    Выполняет план удаления. Возвращает список кортежей (status, message),
    где status — 'ok' | 'error' | 'skip'.
    """
    log = []

    def step(msg):
        if progress:
            progress(msg)

    for m in plan.get("methods", []):
        label = m["label"]
        if cancel and cancel():
            log.append(("skip", label))
            continue
        step(label)
        if m.get("interactive"):
            ok, txt = _run_interactive(m["command"])
        else:
            ok, txt = run_capture(m["command"], timeout=120)
        log.append(("ok" if ok else "error", f"{label} — {txt.strip() if txt else 'готово'}"))

    for p in plan.get("paths", []):
        path = p["path"]
        label = p.get("label", "")
        if cancel and cancel():
            log.append(("skip", path))
            continue
        if not is_safe_to_delete(path):
            log.append(("error", f"{path} — пропущен (небезопасный путь)"))
            continue
        if permanent:
            step(f"Удаление безвозвратно: {path}")
            try:
                permanent_delete(path)
                log.append(("ok", f"удалено: {path} ({label})"))
            except Exception as exc:  # noqa: BLE001
                log.append(("error", f"{path} — {exc}"))
        else:
            step(f"В корзину: {path}")
            ok, err = recycle(path)
            if ok:
                log.append(("ok", f"в корзину: {path} ({label})"))
            else:
                log.append(("error", f"{path} — не удалось переместить (код {err})"))

    return log


def describe_plan(plan):
    """Текстовое описание плана для предпросмотра."""
    lines = []
    if plan["methods"]:
        lines.append("Будет запущено удаление через:")
        for m in plan["methods"]:
            lines.append(f"  • {m['label']}")
    if plan["paths"]:
        lines.append("Будет перемещено в Корзину / удалено:")
        for p in plan["paths"]:
            lines.append(f"  • {p['path']}  [{p.get('label', '')}]")
    for w in plan.get("warnings", []):
        lines.append(f"  ⚠ {w}")
    if not plan["methods"] and not plan["paths"]:
        lines.append("  (ничего не найдено для удаления)")
    return "\n".join(lines)
