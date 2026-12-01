# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

import catalog
import uninstall


def empty_facts():
    return {
        "registry": [],
        "startmenu": [],
        "npm": {},
        "pip": {},
        "pipx": {},
        "winget": "",
        "scoop": "",
        "choco": "",
        "uv": "",
        "appx": set(),
        "vscode_ext": set(),
        "dirs": [],
    }


class UninstallTest(unittest.TestCase):
    def test_human_size(self):
        self.assertEqual(uninstall.human_size(0), "0 Б")
        self.assertEqual(uninstall.human_size(1024), "1.0 КБ")
        self.assertEqual(uninstall.human_size(5 * 1024 ** 3), "5.0 ГБ")

    def test_safe_delete_protected(self):
        self.assertFalse(uninstall.is_safe_to_delete("C:\\"))
        self.assertFalse(uninstall.is_safe_to_delete(os.path.expanduser("~")))
        if os.environ.get("WINDIR"):
            self.assertFalse(uninstall.is_safe_to_delete(os.environ["WINDIR"]))

    def test_safe_delete_ok(self):
        d = tempfile.mkdtemp()
        try:
            self.assertTrue(uninstall.is_safe_to_delete(d))
        finally:
            os.rmdir(d)

    def test_ollama_plan(self):
        r = {"name": "Ollama: llama3.1", "ollama_model": "llama3.1"}
        plan = uninstall.build_plan(r, {})
        self.assertEqual(plan["methods"][0]["command"], ["ollama", "rm", "llama3.1"])

    def test_path_size(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "a.bin"), "wb") as fh:
                fh.write(b"x" * 1000)
            with open(os.path.join(d, "b.bin"), "wb") as fh:
                fh.write(b"y" * 500)
            self.assertEqual(uninstall.path_size(d), 1500)
        finally:
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            os.rmdir(d)

    def test_build_plan_config_dir(self):
        d = tempfile.mkdtemp()
        try:
            data = catalog.builtin_catalog()
            data["tools"] = [{
                "name": "FakeTool", "vendor": "", "kind": "cli", "category": "coding",
                "exes": [], "npm": [], "pip": [], "pipx": [], "winget": [],
                "scoop": [], "choco": [], "registry": [], "startmenu": [],
                "config_dirs": [d], "install_dirs": [], "vscode_ext": [], "appx": [],
                "confirm_cmd": [], "version_cmd": [], "note": "",
            }]
            catalog.load_catalog(data)
            try:
                r = {"name": "FakeTool", "registry_entry": None}
                plan = uninstall.build_plan(r, empty_facts())
                self.assertTrue(any(p["path"] == d for p in plan["paths"]))
            finally:
                catalog.load_catalog(catalog.builtin_catalog())
        finally:
            os.rmdir(d)


if __name__ == "__main__":
    unittest.main()
