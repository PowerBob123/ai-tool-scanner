# -*- coding: utf-8 -*-
import unittest

import scanner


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
        "ollama_models": [],
        "vscode_ext": set(),
        "appx": set(),
        "dirs": [],
    }


def make_tool(**overrides):
    t = {
        "name": "Test",
        "vendor": "",
        "kind": "cli",
        "category": "coding",
        "exes": [],
        "npm": [],
        "pip": [],
        "pipx": [],
        "winget": [],
        "scoop": [],
        "choco": [],
        "registry": [],
        "startmenu": [],
        "config_dirs": [],
        "install_dirs": [],
        "vscode_ext": [],
        "appx": [],
        "confirm_cmd": [],
        "version_cmd": [],
        "note": "",
    }
    t.update(overrides)
    return t


class ScannerTest(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(scanner._norm("A-b_C"), "abc")
        self.assertEqual(scanner._norm("My.Pkg"), "mypkg")

    def test_npm_found(self):
        facts = empty_facts()
        facts["npm"] = {"test-cli": "1.2.3"}
        r = scanner.check_tool(make_tool(npm=["test-cli"]), facts)
        self.assertTrue(r["found"])
        self.assertEqual(r["version"], "1.2.3")

    def test_pip_found(self):
        facts = empty_facts()
        facts["pip"] = {"mypkg": {"name": "mypkg", "version": "2.0"}}
        r = scanner.check_tool(make_tool(pip=["mypkg"]), facts)
        self.assertTrue(r["found"])
        self.assertEqual(r["version"], "2.0")

    def test_registry_found(self):
        facts = empty_facts()
        facts["registry"] = [{
            "name": "Test Tool", "publisher": "", "version": "9.9",
            "location": "", "uninstall": "", "quiet": "",
        }]
        r = scanner.check_tool(make_tool(registry=["Test Tool"]), facts)
        self.assertTrue(r["found"])
        self.assertEqual(r["registry_entry"]["version"], "9.9")

    def test_not_found(self):
        r = scanner.check_tool(make_tool(), empty_facts())
        self.assertFalse(r["found"])
        self.assertEqual(r["version"], "")


if __name__ == "__main__":
    unittest.main()
