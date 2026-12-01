# -*- coding: utf-8 -*-
"""Автообновление каталога инструментов с GitHub.

Каталог хранится в репозитории как catalog.json и обновляется независимо от
самой программы. Приложение скачивает его и подменяет встроенный каталог,
если удалённая версия новее.
"""

from __future__ import annotations

import json
import urllib.request

import catalog

CATALOG_URL = "https://raw.githubusercontent.com/PowerBob123/ai-tool-scanner/main/catalog.json"


def fetch_catalog(url: str = CATALOG_URL, timeout: int = 12):
    """Скачивает каталог. Возвращает (data_dict, None) или (None, error)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ai-tool-scanner"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
        return json.loads(raw), None
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)


def update_catalog(url: str = CATALOG_URL, timeout: int = 12, force: bool = False):
    """
    Скачивает и применяет каталог, если удалённая версия новее (или force=True).
    Возвращает (ok, message).
    """
    data, err = fetch_catalog(url, timeout)
    if err:
        return False, f"Не удалось скачать каталог: {err}"

    remote_version = data.get("version", 0) if isinstance(data, dict) else 0
    if not force and remote_version <= catalog.get_catalog_version():
        return True, f"Каталог актуален (версия {catalog.get_catalog_version()})"

    ok, err2 = catalog.load_catalog(data)
    if not ok:
        return False, f"Некорректный каталог: {err2}"
    msg = f"Каталог обновлён до версии {catalog.get_catalog_version()} ({len(catalog.get_tools())} инструментов)"
    return True, msg
