import os
import unittest
from pathlib import Path

import latex_env


class TestLatexEnv(unittest.TestCase):
    def test_ensure_texlive_env(self):
        info = latex_env.ensure_texlive_env()
        self.assertIsInstance(info, dict)
        self.assertIn("ok", info)
        self.assertIn("pdflatex", info)
        self.assertIn("version", info)
        self.assertTrue(info["ok"], "pdflatex must be available in environment")

    def test_get_latex_status(self):
        status = latex_env.get_latex_status()
        self.assertIsInstance(status, dict)
        self.assertTrue(status["ok"])
        self.assertTrue(status["pdflatex"].endswith("pdflatex"))

    def test_shell_preamble(self):
        root = Path("/tmp/test_root")
        build = Path("/tmp/test_build")
        preamble = latex_env.get_tex_shell_preamble(root, build)
        self.assertIn("TEXINPUTS", preamble)
        self.assertIn("BIBINPUTS", preamble)
        self.assertIn(root.as_posix(), preamble)
        self.assertIn(build.as_posix(), preamble)


if __name__ == "__main__":
    unittest.main()
