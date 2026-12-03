import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import latex_env


class TestLatexEnv(unittest.TestCase):
    def _make_fake_texlive(self, tmpdir: str) -> Path:
        bin_dir = Path(tmpdir) / "texlive_bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        pdflatex = bin_dir / "pdflatex"
        pdflatex.write_text("#!/bin/sh\necho 'pdfTeX 3.141592653 (TeX Live 2024)'\n", encoding="utf-8")
        pdflatex.chmod(pdflatex.stat().st_mode | stat.S_IXUSR)
        return bin_dir

    def test_ensure_texlive_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_bin = self._make_fake_texlive(tmpdir)
            with mock.patch.dict(os.environ, {"TEXLIVE_BIN": str(fake_bin), "PATH": ""}, clear=False), \
                 mock.patch.object(latex_env, "KNOWN_TEXLIVE_PATHS", []), \
                 mock.patch.object(latex_env, "_try_module_load_texlive", return_value=None):
                info = latex_env.ensure_texlive_env()
        self.assertIsInstance(info, dict)
        self.assertIn("ok", info)
        self.assertIn("pdflatex", info)
        self.assertIn("version", info)
        self.assertTrue(info["ok"])
        self.assertTrue(info["pdflatex"].endswith("pdflatex"))
        self.assertIn("pdfTeX", info["version"])

    def test_get_latex_status(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_bin = self._make_fake_texlive(tmpdir)
            with mock.patch.dict(os.environ, {"PATH": str(fake_bin)}, clear=False):
                status = latex_env.get_latex_status()
        self.assertIsInstance(status, dict)
        self.assertTrue(status["ok"])
        self.assertTrue(status["pdflatex"].endswith("pdflatex"))

    def test_get_latex_status_without_pdflatex(self):
        with mock.patch.dict(os.environ, {"TEXLIVE_BIN": "", "PATH": ""}, clear=False), \
             mock.patch.object(latex_env, "KNOWN_TEXLIVE_PATHS", []), \
             mock.patch.object(latex_env, "_try_module_load_texlive", return_value=None):
            status = latex_env.ensure_texlive_env()
        self.assertIsInstance(status, dict)
        self.assertFalse(status["ok"])
        self.assertEqual(status["pdflatex"], "")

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
