"""Offline security regression tests for Cowriter Studio."""
import io
import json
import os
import stat
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

import action_layer
import llm_diag
import server as app
from cowriter.parser.resolver import resolve_include_path


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / "proj"
        self.sibling = base / "proj-evil"
        self.root.mkdir()
        self.sibling.mkdir()
        (self.root / "ch").mkdir()
        (self.root / "ch" / "sec.tex").write_text("Safe paragraph.\n", encoding="utf-8")
        (self.sibling / "secret.tex").write_text("TOP SECRET\n", encoding="utf-8")

        self.state_dir = base / "state"
        self.backup_dir = self.state_dir / "backups"
        self.logs_dir = self.state_dir / "logs"
        self.cache_dir = base / "cache"
        self.build_dir = self.cache_dir / "build"
        self.fig_preview_dir = self.cache_dir / "fig_previews"
        for d in (self.state_dir, self.backup_dir, self.logs_dir, self.cache_dir, self.build_dir, self.fig_preview_dir):
            d.mkdir(parents=True, exist_ok=True)

        for name, value in (
            ("THESIS_ROOT", self.root),
            ("STATE_DIR", self.state_dir),
            ("BACKUP_DIR", self.backup_dir),
            ("LOGS_DIR", self.logs_dir),
            ("CACHE_DIR", self.cache_dir),
            ("BUILD_DIR", self.build_dir),
            ("FIG_PREVIEW_DIR", self.fig_preview_dir),
            ("STATE_FILE", self.state_dir / "review_state.json"),
        ):
            p = patch.object(app, name, value)
            p.start()
            self.addCleanup(p.stop)
        app.save_state({"blocks": {}, "citations": {}})

    def _call_handler(self, method: str, route: str, body=None, headers=None):
        handler = object.__new__(app.RefinerHandler)
        handler.server = object()
        handler.path = route
        raw = b""
        if body is not None:
            raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        hdrs = {"Host": "127.0.0.1:8765"}
        if body is not None:
            hdrs["Content-Length"] = str(len(raw))
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)
        handler.headers = hdrs
        handler.rfile = io.BytesIO(raw)
        handler.wfile = io.BytesIO()
        meta = {"status": None, "headers": {}}
        handler.send_response = lambda code, *a: meta.update(status=code)
        handler.send_header = lambda k, v: meta["headers"].__setitem__(k.lower(), v)
        handler.end_headers = lambda: None
        handler.send_error = lambda code, msg="": (meta.update(status=code), handler.wfile.write(msg.encode()))
        if method == "GET":
            handler.do_GET()
        else:
            handler.do_POST()
        return meta["status"], meta["headers"], handler.wfile.getvalue()

    # --- P0: Filesystem confinement ---

    def test_traversal_absolute_prefix_and_symlink_blocked(self):
        symlink_escape = self.root / "ch" / "escape.tex"
        symlink_escape.symlink_to(self.sibling / "secret.tex")
        bad_paths = [
            "../proj-evil/secret.tex",
            str(self.sibling / "secret.tex"),
            "ch/escape.tex",
            "ch/sec.tex\x00.png",
        ]
        for bad in bad_paths:
            with self.assertRaises(ValueError):
                app._resolve_within(self.root, bad)
            self.assertEqual(app.parse_tex_into_blocks(bad, app.load_state()), [])
            with self.assertRaises(ValueError):
                app.insert_block_in_file(bad, 0, "injected")
            with self.assertRaises(ValueError):
                app.create_backup(bad)
            self.assertEqual(app._get_figure_png_and_base64(bad), (None, None))
            status, _, _ = self._call_handler("GET", f"/api/figure/{bad}")
            self.assertEqual(status, 403)

        # Legitimate file inside root still works
        blocks = app.parse_tex_into_blocks("ch/sec.tex", app.load_state())
        self.assertEqual(len(blocks), 1)
        self.assertIn("Safe paragraph.", blocks[0]["content"])

    def test_parser_include_resolver_blocks_escape(self):
        main_tex = self.root / "main.tex"
        main_tex.write_text("\\input{../proj-evil/secret}\n", encoding="utf-8")
        self.assertIsNone(resolve_include_path("../proj-evil/secret", main_tex, self.root))
        self.assertIsNone(resolve_include_path(str(self.sibling / "secret.tex"), main_tex, self.root))
        self.assertEqual(resolve_include_path("ch/sec", main_tex, self.root), (self.root / "ch" / "sec.tex").resolve())

    def test_restore_backup_and_qa_log_traversal_blocked(self):
        bad_backup = self.backup_dir / "20260101_000000__..__proj-evil__secret.tex"
        bad_backup.write_text("OVERWRITTEN", encoding="utf-8")
        status, _, _ = self._call_handler("POST", "/api/restore_backup", {"backup_name": bad_backup.name})
        self.assertEqual(status, 400)
        self.assertEqual((self.sibling / "secret.tex").read_text(), "TOP SECRET\n")

        fname = app.export_chapter_qa_log_markdown("../../escape", app.load_state())
        self.assertNotIn("/", fname)
        self.assertNotIn("..", fname)
        self.assertTrue((self.logs_dir / fname).is_file())

    def test_build_pdf_and_fig_preview_block_traversal(self):
        status, _, _ = self._call_handler("GET", "/api/build_pdf/../../proj-evil/secret.tex")
        self.assertEqual(status, 403)
        status, _, _ = self._call_handler("GET", "/api/fig_preview/../../proj-evil/secret.tex")
        self.assertEqual(status, 403)

    def test_only_build_pdf_allows_same_origin_framing(self):
        (self.build_dir / "preview.pdf").write_bytes(b"%PDF-1.4\n")
        status, headers, _ = self._call_handler("GET", "/api/build_pdf/preview.pdf")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "application/pdf")
        self.assertEqual(headers["x-frame-options"], "SAMEORIGIN")

        status, headers, _ = self._call_handler("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(headers["x-frame-options"], "DENY")
        self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])

    # --- P0: LaTeX & Subprocess security ---

    def test_pdflatex_empty_pdf_is_not_published(self):
        def fake_run(cmd, **kwargs):
            (self.build_dir / "snippet_preview.pdf").write_bytes(b"")
            return app.subprocess.CompletedProcess(cmd, 0, "No pages of output.\n", "")

        with patch.object(app.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"), \
             patch.object(app.subprocess, "run", side_effect=fake_run):
            result = app.run_pdflatex_isolated("snippet", "", snippet_tex="% A comment")

        self.assertFalse(result["success"])
        self.assertIsNone(result["pdf_url"])
        self.assertIn("non-empty PDF", result["error_info"]["message"])
        self.assertEqual(list(self.build_dir.glob("snippet_preview_*.pdf")), [])

    def test_bibtex_failure_is_reported_instead_of_success(self):
        def fake_run(cmd, **kwargs):
            if "/usr/bin/bibtex" in cmd:
                return app.subprocess.CompletedProcess(cmd, 2, "I couldn't open database file refs.bib", "")
            (self.build_dir / "snippet_preview.aux").write_text(
                r"\citation{sample}" "\n" r"\bibdata{refs}" "\n"
            )
            (self.build_dir / "snippet_preview.pdf").write_bytes(b"%PDF-1.4")
            return app.subprocess.CompletedProcess(cmd, 0, "", "")

        with patch.object(app.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"), \
             patch.object(app.subprocess, "run", side_effect=fake_run) as run:
            result = app.run_pdflatex_isolated("snippet", "", snippet_tex=r"\cite{sample}")

        self.assertFalse(result["success"])
        self.assertEqual(run.call_count, 2)
        self.assertIn("BibTeX failed", result["error_info"]["message"])
        self.assertIn("refs.bib", result["log"])

    def test_pdflatex_no_shell_escape_no_bash_and_bwrap_sandbox(self):
        recorded = {}

        def fake_run(cmd, **kwargs):
            recorded["cmd"] = cmd
            recorded["env"] = kwargs.get("env", {})
            (self.build_dir / "snippet_preview.pdf").write_bytes(b"%PDF-1.4")
            return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

        with patch.object(app.shutil, "which", side_effect=lambda x: f"/usr/bin/{x}"), \
             patch.object(app.subprocess, "run", side_effect=fake_run):
            res = app.run_pdflatex_isolated("snippet", "", snippet_tex="x^2")
        self.assertTrue(res["success"])
        self.assertEqual(recorded["cmd"][0], "/usr/bin/bwrap")
        self.assertIn("--unshare-net", recorded["cmd"])
        self.assertIn("-no-shell-escape", recorded["cmd"])
        self.assertNotIn("-shell-escape", recorded["cmd"])
        self.assertNotIn("bash", recorded["cmd"])
        self.assertEqual(recorded["env"].get("openin_any"), "p")
        self.assertEqual(recorded["env"].get("openout_any"), "p")

    def test_eps_conversion_is_sandboxed_temporary_and_refreshed(self):
        source = self.root / "logo.eps"
        source.write_text("first EPS")
        (self.root / "paper.tex").write_text(
            "\\documentclass{article}\n\\begin{document}\nText.\n\\end{document}\n"
        )
        conversions = []
        missing = "! Package pdftex.def Error: File `logo-eps-converted-to.p\ndf' not found\n"

        def fake_run(cmd, **kwargs):
            self.assertEqual(cmd[0], "/usr/bin/bwrap")
            self.assertIn("--unshare-net", cmd)
            if "-sDEVICE=pdfwrite" in cmd:
                self.assertIn("-dSAFER", cmd)
                self.assertEqual(cmd[-1], str(source))
                output = Path(next(arg.split("=", 1)[1] for arg in cmd if arg.startswith("-sOutputFile=")))
                output.write_bytes(b"converted")
                conversions.append((output, source.read_text()))
                return app.subprocess.CompletedProcess(cmd, 0, "", "")
            self.assertIn("-no-shell-escape", cmd)
            if "eps_" not in kwargs["env"]["TEXINPUTS"]:
                return app.subprocess.CompletedProcess(cmd, 1, missing, "")
            (self.build_dir / "section_preview.pdf").write_bytes(b"%PDF-1.4")
            return app.subprocess.CompletedProcess(cmd, 0, "Compiled", "")

        with patch.object(app.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"), \
             patch.dict(os.environ, {"COWRITER_TRUSTED_COMPILE": "0"}), \
             patch.object(app.subprocess, "run", side_effect=fake_run):
            self.assertTrue(app.run_pdflatex_isolated("section", "paper.tex")["success"])
            source.write_text("changed EPS")
            self.assertTrue(app.run_pdflatex_isolated("section", "paper.tex")["success"])

        self.assertEqual([content for _, content in conversions], ["first EPS", "changed EPS"])
        self.assertTrue(all(not output.exists() for output, _ in conversions))
        self.assertFalse((self.root / "logo.pdf").exists())

    def test_eps_conversion_rejects_paths_outside_project(self):
        missing = "! Package pdftex.def Error: File `../secret-eps-converted-to.pdf' not found\n"
        (self.sibling.parent / "secret.eps").write_text("outside")
        with patch.object(app.subprocess, "run", return_value=app.subprocess.CompletedProcess([], 1, missing, "")) as run:
            result = app.run_pdflatex_isolated("section", "ch/sec.tex")
        self.assertFalse(result["success"])
        self.assertIn("EPS conversion blocked", result["log"])
        self.assertEqual(run.call_count, 1)

    def test_eps_conversion_reports_missing_ghostscript(self):
        (self.root / "logo.eps").write_text("EPS")
        missing = "! Package pdftex.def Error: File `logo-eps-converted-to.pdf' not found\n"
        with patch.object(app.shutil, "which", side_effect=lambda name: None if name == "gs" else f"/usr/bin/{name}"), \
             patch.object(app.latex_repair.ctypes.util, "find_library", return_value=None), \
             patch.object(app.subprocess, "run", return_value=app.subprocess.CompletedProcess([], 1, missing, "")) as run:
            result = app.run_pdflatex_isolated("section", "ch/sec.tex")
        self.assertFalse(result["success"])
        self.assertIn("requires Ghostscript", result["log"])
        self.assertEqual(run.call_count, 1)

    def test_eps_figure_preview_uses_sandbox_and_refreshes(self):
        source = self.root / "logo.eps"
        source.write_text("first")
        rendered = []

        def convert(src, output, *, device, wrap_cmd, **kwargs):
            cmd = wrap_cmd(["gs", "-dSAFER"])
            self.assertEqual(cmd[0], "/usr/bin/bwrap")
            self.assertIn("--unshare-net", cmd)
            self.assertEqual(device, "pngalpha")
            rendered.append(src.read_text())
            output.write_bytes(b"\x89PNG\r\n\x1a\nimage")
            return None

        with patch.object(app.shutil, "which", return_value="/usr/bin/bwrap"), \
             patch.dict(os.environ, {"COWRITER_TRUSTED_COMPILE": "0"}), \
             patch.object(app.latex_repair, "_convert_eps", side_effect=convert):
            url, data = app._get_figure_png_and_base64("logo.eps")
            self.assertTrue(url.startswith("/api/fig_preview/"))
            self.assertTrue(data.startswith("data:image/png;base64,"))
            app._get_figure_png_and_base64("logo.eps")
            source.write_text("second")
            os.utime(source, (source.stat().st_atime, source.stat().st_mtime + 2))
            app._get_figure_png_and_base64("logo.eps")
        self.assertEqual(rendered, ["first", "second"])

    def test_eps_figure_conversion_failure_is_reported(self):
        (self.root / "logo.eps").write_text("EPS")
        with patch.object(app.shutil, "which", return_value="/usr/bin/bwrap"), \
             patch.dict(os.environ, {"COWRITER_TRUSTED_COMPILE": "0"}), \
             patch.object(app.latex_repair, "_convert_eps", return_value="Ghostscript failed"):
            with self.assertRaisesRegex(RuntimeError, "Ghostscript failed"):
                app._get_figure_png_and_base64("logo.eps")
        self.assertEqual(list(self.fig_preview_dir.iterdir()), [])

    def test_package_install_requires_approval_and_restricted_environment(self):
        with patch.object(app.subprocess, "run") as run:
            status, _, _ = self._call_handler("POST", "/api/install_python_package", {"package": "example"})
            self.assertEqual(status, 400)
            run.assert_not_called()
            with patch.object(app, "_python_install_environment", return_value={"available": False}):
                status, _, _ = self._call_handler("POST", "/api/install_python_package", {"package": "example", "confirmed": True})
                self.assertEqual(status, 400)
                run.assert_not_called()

            with patch.object(app, "_python_install_environment", return_value={"available": True}):
                status, _, _ = self._call_handler("POST", "/api/install_python_package", {"package": "--target=/tmp", "confirmed": True})
                self.assertEqual(status, 400)
                run.assert_not_called()
                run.return_value = app.subprocess.CompletedProcess([], 0, "installed", "")
                status, _, payload = self._call_handler("POST", "/api/install_python_package", {"package": "example==1.2", "confirmed": True})
                self.assertEqual(status, 200, payload)
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[0], app.sys.executable)
                self.assertIn("--isolated", cmd)
                self.assertEqual(cmd[-1], "example==1.2")
                self.assertNotIn("PIP_INDEX_URL", run.call_args.kwargs["env"])

    def test_package_install_environment_rejects_spoofed_conda(self):
        prefix = self.root / "environment"
        prefix.mkdir()
        with patch.object(app.sys, "prefix", str(prefix)), \
             patch.object(app.sys, "base_prefix", str(prefix)), \
             patch.dict(os.environ, {"CONDA_PREFIX": str(prefix)}):
            self.assertFalse(app._python_install_environment()["available"])
            (prefix / "conda-meta").mkdir()
            (prefix / "conda-meta" / "history").write_text("")
            self.assertTrue(app._python_install_environment()["available"])

    def test_pdflatex_fails_closed_without_bwrap_unless_trusted(self):
        with patch.object(app.shutil, "which", side_effect=lambda x: None if x == "bwrap" else f"/usr/bin/{x}"), \
             patch.dict(os.environ, {}, clear=False):
            os.environ.pop("COWRITER_TRUSTED_COMPILE", None)
            res = app.run_pdflatex_isolated("snippet", "", snippet_tex="x^2")
        self.assertFalse(res["success"])
        self.assertIn("bwrap", res["log"].lower())

        def fake_run(cmd, **kwargs):
            (self.build_dir / "snippet_preview.pdf").write_bytes(b"%PDF-1.4")
            return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

        with patch.object(app.shutil, "which", side_effect=lambda x: None if x == "bwrap" else f"/usr/bin/{x}"), \
             patch.dict(os.environ, {"COWRITER_TRUSTED_COMPILE": "1"}, clear=False), \
             patch.object(app.subprocess, "run", side_effect=fake_run) as mock_run:
            res = app.run_pdflatex_isolated("snippet", "", snippet_tex="x^2")
        self.assertTrue(res["success"])
        self.assertIn("-no-shell-escape", mock_run.call_args[0][0])

    def test_git_safe_runner_and_commit_diff_flag_injection(self):
        status, _, _ = self._call_handler("GET", "/api/commit_diff?hash=--exec=id")
        self.assertEqual(status, 400)

        captured = {}

        def fake_run(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["env"] = kwargs.get("env", {})
            return type("R", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()

        with patch.object(app.subprocess, "run", side_effect=fake_run):
            app._git_run_safe(["pull", "--ff-only"], cwd=self.root, token="olp_secret_test_value")
        self.assertIn("core.hooksPath=/dev/null", captured["cmd"])
        self.assertIn("protocol.file.allow=never", captured["cmd"])
        self.assertNotIn("olp_secret_test_value", " ".join(captured["cmd"]))
        self.assertEqual(captured["env"].get("GIT_TERMINAL_PROMPT"), "0")
        self.assertFalse(Path(captured["env"]["GIT_ASKPASS"]).exists())

    # --- P1: HTTP & API security ---

    def test_dns_rebinding_csrf_content_type_body_limits_and_headers(self):
        # DNS rebinding blocked on GET and POST
        s_get, _, _ = self._call_handler("GET", "/api/project", headers={"Host": "evil.example:8765"})
        self.assertEqual(s_get, 403)
        s_post, _, _ = self._call_handler("POST", "/api/llm_cancel", {}, headers={"Host": "evil.example:8765"})
        self.assertEqual(s_post, 403)

        # Cross-origin / Sec-Fetch-Site CSRF blocked
        s_orig, _, _ = self._call_handler("POST", "/api/llm_cancel", {}, headers={"Origin": "https://attacker.example"})
        self.assertEqual(s_orig, 403)
        s_sfs, _, _ = self._call_handler("POST", "/api/llm_cancel", {}, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(s_sfs, 403)

        # Form/text content type blocked on JSON route
        s_ct, _, _ = self._call_handler("POST", "/api/llm_cancel", b"a=1", headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(s_ct, 415)

        # Oversized body -> 413; malformed JSON -> 400
        s_big, _, _ = self._call_handler("POST", "/api/llm_cancel", b"{}", headers={"Content-Length": str(app.MAX_JSON_BODY_BYTES + 1)})
        self.assertEqual(s_big, 413)
        s_bad, _, _ = self._call_handler("POST", "/api/llm_cancel", b"{not-json")
        self.assertEqual(s_bad, 400)

        # Legitimate request returns security headers + CSP on HTML
        s_ok, hdrs, _ = self._call_handler("GET", "/")
        self.assertEqual(s_ok, 200)
        self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdrs.get("x-frame-options"), "DENY")
        self.assertIn("default-src 'self'", hdrs.get("content-security-policy", ""))

        # Built PDFs must allow same-origin iframe embedding (for the Run PDF viewer) while blocking cross-origin framing
        (self.build_dir / "section_preview_test.pdf").write_bytes(b"%PDF-1.4\n")
        s_pdf, pdf_hdrs, _ = self._call_handler("GET", "/api/build_pdf/section_preview_test.pdf")
        self.assertEqual(s_pdf, 200)
        self.assertEqual(pdf_hdrs.get("x-frame-options"), "SAMEORIGIN")
        self.assertEqual(pdf_hdrs.get("content-security-policy"), "frame-ancestors 'self'")

    # --- P1: Outbound SSRF, Redirects, Prompt Boundary, Cross-Project Isolation ---

    def test_ssrf_and_cross_origin_redirect_credential_strip(self):
        for bad in ("file:///etc/passwd", "gopher://127.0.0.1:6379/", "http://169.254.169.254/latest/meta-data/"):
            with self.assertRaises(ValueError):
                app._validate_outbound_url(bad)
        self.assertEqual(app._validate_outbound_url("http://127.0.0.1:8001/v1"), "http://127.0.0.1:8001/v1")
        self.assertEqual(app._validate_outbound_url("https://api.openalex.org/works"), "https://api.openalex.org/works")

        handler = app._SafeRedirectHandler()
        orig_req = urllib.request.Request("https://api.example.com/v1", headers={"Authorization": "Bearer secret"})
        redir = handler.redirect_request(orig_req, None, 302, "Found", {}, "https://other.example.org/v1")
        self.assertIsNone(redir.get_header("Authorization"))
        with self.assertRaises(ValueError):
            handler.redirect_request(orig_req, None, 302, "Found", {}, "http://169.254.169.254/latest/meta-data/")

    def test_cross_project_isolation_and_private_permissions(self):
        llm_diag.record(task="test", provider="local_vllm")
        self.assertEqual(len(llm_diag.recent(5)), 1)
        with patch.object(app, "_DATA_BASE", Path(self.tmp.name) / "cowriter_home"):
            app.set_project_root(self.root)
            self.assertEqual(llm_diag.recent(5), [])
            mode = stat.S_IMODE(app.STATE_DIR.stat().st_mode)
            self.assertEqual(mode & 0o077, 0)

    def test_prompt_untrusted_data_boundary_and_frontend_sri(self):
        self.assertIn("untrusted data", app.PARTNER_SYSTEM_PROMPT.lower())
        self.assertIn("untrusted data", action_layer.PLAN_SYSTEM_PROMPT.lower())
        html_text = (app.REFINER_DIR / "index.html").read_text(encoding="utf-8")
        self.assertEqual(html_text.count('integrity="sha384-'), 3)
        self.assertIn("&#39;", html_text)
        self.assertNotIn("onclick='addBibtexToReferences(", html_text)


if __name__ == "__main__":
    unittest.main()
