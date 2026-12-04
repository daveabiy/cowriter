"""Licensing and SPDX compliance tests for Cowriter Studio."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class LicensingComplianceTests(unittest.TestCase):
    def test_license_files_and_notice_exist(self):
        agpl_root = (ROOT / "LICENSE").read_text(encoding="utf-8")
        agpl_copy = (ROOT / "LICENSES" / "AGPL-3.0-or-later.txt").read_text(encoding="utf-8")
        apache_parser = (ROOT / "cowriter" / "parser" / "LICENSE").read_text(encoding="utf-8")
        apache_copy = (ROOT / "LICENSES" / "Apache-2.0.txt").read_text(encoding="utf-8")

        self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", agpl_root)
        self.assertEqual(agpl_root, agpl_copy)
        self.assertIn("Apache License", apache_parser)
        self.assertEqual(apache_parser, apache_copy)

        notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("AGPL-3.0-or-later", notice)
        self.assertIn("Apache License 2.0", notice)
        self.assertIn("v0.1.0", notice)

        cla = (ROOT / "CONTRIBUTOR_CLA.md").read_text(encoding="utf-8")
        self.assertIn("not** a copyright assignment", cla)
        self.assertIn("AGPL-3.0-or-later", cla)
        self.assertIn("Apache-2.0", cla)

    def test_citation_and_bridge_metadata_match(self):
        cff = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
        self.assertIn("AGPL-3.0-or-later", cff)
        self.assertIn("Apache-2.0", cff)
        self.assertNotIn("orchid:", cff)

        pkg = json.loads((ROOT / "bridge" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg.get("license"), "AGPL-3.0-or-later")

    def test_spdx_headers_on_parser_and_studio_sources(self):
        parser_files = sorted((ROOT / "cowriter" / "parser").glob("*.py"))
        self.assertTrue(parser_files)
        for p in parser_files:
            head = p.read_text(encoding="utf-8")[:300]
            self.assertIn("SPDX-License-Identifier: Apache-2.0", head, f"Missing Apache-2.0 SPDX in {p}")

        studio_files = (
            sorted((ROOT / "cowriter").glob("*.py"))
            + [ROOT / "cowriter" / "calm.js", ROOT / "cowriter" / "calm.css", ROOT / "bridge" / "extension.js"]
            + [ROOT / "run.sh", ROOT / "serve_llm.sh"]
            + sorted((ROOT / "scripts").glob("*.sh"))
        )
        for p in studio_files:
            head = p.read_text(encoding="utf-8")[:300]
            self.assertIn("SPDX-License-Identifier: AGPL-3.0-or-later", head, f"Missing AGPL-3.0-or-later SPDX in {p}")


if __name__ == "__main__":
    unittest.main()
