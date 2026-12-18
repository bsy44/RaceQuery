import json
import os
import tempfile
import unittest

from export_static_api import export


class ExportStaticApiTest(unittest.TestCase):
    def test_every_route_is_exported_as_a_json_file(self):
        with tempfile.TemporaryDirectory() as out:
            self.assertEqual(export(out), [])
            for path in ("races/2026.json", "races/2026/1.json", "races/2026/1/Q-results.json",
                         "races/2026/1/track-dominance.json", "drivers/2026/standings.json",
                         "drivers/2026/antonelli/detail.json", "teams/2026/mercedes/stats.json"):
                self.assertTrue(os.path.exists(os.path.join(out, path)), path)
            with open(os.path.join(out, "races/2026/1/Q-results.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["results"][0]["code"], "RUS")
            with open(os.path.join(out, ".htaccess"), encoding="utf-8") as f:
                self.assertIn(".ftp-deploy-sync-state.json", f.read())


if __name__ == "__main__":
    unittest.main()
