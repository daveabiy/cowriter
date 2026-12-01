import json
import tempfile
import unittest
from pathlib import Path

import server as app


class TestProjectApi(unittest.TestCase):
    def setUp(self):
        self.orig_root = app.THESIS_ROOT

    def tearDown(self):
        app.set_project_root(self.orig_root)

    def test_discover_flat_project(self):
        """Test discovering a project that has main.tex directly in the root."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            main_tex = tmppath / "main.tex"
            main_tex.write_text(r"""
\documentclass{article}
\begin{document}
Hello from flat document.
\end{document}
""", encoding="utf-8")
            app.set_project_root(tmppath)
            structure = app.discover_thesis_structure()
            self.assertEqual(len(structure), 1)
            self.assertEqual(structure[0]["id"], "document")
            self.assertIn("main.tex", structure[0]["files"])

    def test_switch_project_root(self):
        """Test set_project_root updates global paths."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            app.set_project_root(tmppath)
            self.assertEqual(app.THESIS_ROOT, tmppath.resolve())
            self.assertTrue(app.DATA_DIR.exists())
            self.assertTrue(app.STATE_DIR.exists())

    def test_discover_multi_chapter_project(self):
        """Test discovering standard multi-chapter structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            ch1 = tmppath / "ch1_intro" / "sections"
            ch1.mkdir(parents=True)
            (ch1 / "01_intro.tex").write_text("Introduction paragraph.", encoding="utf-8")
            
            app.set_project_root(tmppath)
            structure = app.discover_thesis_structure()
            self.assertEqual(len(structure), 1)
            self.assertEqual(structure[0]["id"], "ch1_intro")
            self.assertIn("ch1_intro/sections/01_intro.tex", structure[0]["files"])


if __name__ == "__main__":
    unittest.main()
