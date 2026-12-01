# 🤖 AI Tool Scanner (ИИ-Сканер)

**Сканер установленных ИИ-инструментов для Windows** — находит десктопные приложения и
CLI-утилиты (Codex, Gemini CLI, Claude Code, Qwen, Ollama, Cursor, ChatGPT и ещё ~60),
показывает их в удобном интерфейсе и умеет **безопасно удалять** их вместе с «мусором».

> English version: [README.md](README.md)

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/Windows-10%2F11-0078D6?logo=windows&logoColor=white)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](#)
[![GitHub stars](https://img.shields.io/github/stars/PowerBob123/ai-tool-scanner?style=social)](https://github.com/PowerBob123/ai-tool-scanner)

![AI Tool Scanner](docs/banner.png)

## ✨ Возможности

- 🔍 Поиск **~60 известных ИИ-инструментов**: агенты кода, локальные запуски моделей,
  редакторы с ИИ, десктоп-чаты, генерация изображений, облачные CLI и SDK.
- 🧭 **8 источников обнаружения**: `PATH`, npm, pip/pipx, `winget`/`scoop`/`chocolatey`,
  реестр установленных программ, ярлыки меню «Пуск», MSIX/Store-приложения и
  расширения VS Code.
- 🧠 Поиск **локальных моделей Ollama** (`ollama list`) с удалением через `ollama rm`.
- 🔄 **Автообновление каталога** — список инструментов подгружается из репозитория.
- 🏷️ Определение версий CLI-инструментов.
- 🔎 Фильтр, сортировка, режим «только найденные» и колонка **«Размер»**.
- 🖱️ **Двойной клик по инструменту** — детальная карточка: пути, версия, размер и план удаления.
- 🧹 **Безопасное удаление** с предпросмотром, подсчётом занимаемого места и
  перемещением остатков в Корзину.
- 📄 Экспорт отчёта в **TXT**, **JSON** и **HTML**.
- 💻 **CLI-режим** для автоматизации: `python main.py --cli --json`.

## 🚀 Быстрый старт

Нужен только **Python 3.9+** — никаких сторонних библиотек (чистая стандартная библиотека).

```bat
git clone https://github.com/PowerBob123/ai-tool-scanner.git
cd ai-tool-scanner
python main.py
```

Либо двойной клик по `run.bat`.

### Командная строка

```bat
python main.py --cli             # текстовый отчёт
python main.py --cli --json      # отчёт в JSON
python main.py --cli --found-only
```

## 🔎 Как работает поиск

Для каждого инструмента из [каталога](catalog.py) проверяются:

| Источник | Что ищется |
|----------|------------|
| `PATH` | команды (`codex`, `gemini`, `claude`, `ollama`…) |
| npm / pip / pipx | глобальные пакеты (`@openai/codex`, `vllm`, `aider-chat`…) |
| `winget` / `scoop` / `chocolatey` | установленные пакеты |
| Реестр (`Uninstall`) | GUI-приложения (Cursor, Windsurf, LM Studio…) |
| Меню «Пуск» | ярлыки `.lnk`/`.url` |
| `Get-AppxPackage` | Store-приложения (ChatGPT, Microsoft Copilot) |
| Папки | конфигурация/кэш (`~/.codex`, `~/.ollama`…) |
| Расширения VS Code | Copilot, Cline, Roo Code |

## 🧹 Безопасное удаление

1. Выполните сканирование.
2. Выделите один или несколько найденных инструментов (**Ctrl+клик**).
3. Нажмите **«Удалить…»** — появится предпросмотр: какие команды будут запущены
   (штатный деинсталлятор, `npm uninstall`, `pip uninstall`, …), какие папки/ярлыки
   удалятся и сколько места они занимают.
4. Выберите **«Переместить в Корзину»** (рекомендуется) или **«Удалить безвозвратно»**.

**Почему это безопасно:**

- сначала используются **штатные средства** (деинсталлятор из реестра, менеджеры
  пакетов, `code --uninstall-extension`, `Remove-AppxPackage`);
- папки и ярлыки по умолчанию **перемещаются в Корзину** (восстановимо);
- каждый путь проходит проверку: программа не удалит корень диска, профиль
  пользователя, системные папки или саму себя;
- ничего не удаляется без явного подтверждения.

## 📁 Структура

| Файл | Назначение |
|------|------------|
| [`main.py`](main.py) | Графический интерфейс (Tkinter) + CLI |
| [`scanner.py`](scanner.py) | Движок обнаружения |
| [`uninstall.py`](uninstall.py) | Безопасное удаление + Корзина + размер |
| [`updater.py`](updater.py) | Автообновление каталога |
| [`catalog.py`](catalog.py) | Встроенный каталог инструментов |
| [`catalog.json`](catalog.json) | Удалённый каталог (скачивается приложением) |
| [`run.bat`](run.bat) | Запуск двойным кликом |
| [`tests/`](tests) | Unit-тесты |
| [`assets/`](assets) | Иконки |
| [`packaging/`](packaging) | Манифесты Scoop / Chocolatey / winget |
| [`docs/banner.png`](docs/banner.png) | Баннер |

## ➕ Как добавить свой инструмент

В [`catalog.py`](catalog.py) добавьте запись в список `TOOLS`:

```python
{
    "name": "Мой инструмент",
    "vendor": "Вендор",
    "kind": "cli",                 # 'gui' | 'cli' | 'both'
    "category": "coding",          # ключ из CATEGORIES
    "exes": ["mytool", "mytool.exe"],
    "npm": ["my-tool"],            # npm-пакет
    "pip": ["mytool"],             # pip-пакет
    "winget": ["Vendor.MyTool"],
    "registry": ["My Tool"],       # подстрока DisplayName в реестре
    "config_dirs": ["~/.mytool"],
    "install_dirs": ["%LOCALAPPDATA%\\Programs\\MyTool"],
    "vscode_ext": [],
    "appx": [],                    # имя MSIX-пакета
    "version_cmd": [["--version"]],
}
```

Дополнительные «мусорные» папки задаются в словаре `EXTRA_CLEANUP` того же файла.

## 📄 Лицензия

[MIT](LICENSE) © 2026 PowerBob123
