# -*- coding: utf-8 -*-
import unittest

import catalog


class CatalogTest(unittest.TestCase):
    def test_tools_have_required_fields(self):
        cats = set(catalog.get_categories())
        for t in catalog.get_tools():
            self.assertIsInstance(t.get("name"), str)
            self.assertTrue(t["name"])
            self.assertIn(t.get("kind"), ("gui", "cli", "both"), t["name"])
            self.assertIn(t.get("category"), cats, t["name"])

    def test_names_unique(self):
        names = [t["name"] for t in catalog.get_tools()]
        self.assertEqual(len(names), len(set(names)), "имена инструментов должны быть уникальны")

    def test_builtin_roundtrip(self):
        data = catalog.builtin_catalog()
        ok, err = catalog.load_catalog(data)
        self.assertTrue(ok, err)
        self.assertEqual(len(catalog.get_tools()), len(catalog.TOOLS))
        catalog.load_catalog(catalog.builtin_catalog())

    def test_validate_rejects_bad(self):
        self.assertFalse(catalog.validate_catalog(None)[0])
        self.assertFalse(catalog.validate_catalog({"tools": []})[0])
        self.assertFalse(catalog.validate_catalog({"tools": [{"name": ""}]})[0])

    def test_to_json_loads(self):
        import json

        data = json.loads(catalog.to_json())
        self.assertEqual(data["tools"][0]["name"], catalog.TOOLS[0]["name"])
        self.assertIn("extra_cleanup", data)
        self.assertIn("categories", data)


if __name__ == "__main__":
    unittest.main()
