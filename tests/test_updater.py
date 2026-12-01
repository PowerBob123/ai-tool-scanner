# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest

import catalog
import updater


class UpdaterTest(unittest.TestCase):
    def test_update_force_from_file(self):
        data = catalog.builtin_catalog()
        data["version"] = catalog.get_catalog_version() + 100
        fd, path = tempfile.mkstemp(suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            url = "file:///" + path.replace("\\", "/")
            ok, msg = updater.update_catalog(url=url, force=True)
            self.assertTrue(ok, msg)
            self.assertEqual(catalog.get_catalog_version(), data["version"])
        finally:
            catalog.load_catalog(catalog.builtin_catalog())
            if os.path.exists(path):
                os.unlink(path)


if __name__ == "__main__":
    unittest.main()
