"""Regression and workflow-comparison tests for the iterative LaTeX repair engine."""
import io
import json
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import latex_env
import latex_repair
import server as app


# Original minimal EPS graphic for the Ghostscript conversion tests.
SAMPLE_EPS = """%!PS-Adobe-3.0 EPSF-3.0
%%BoundingBox: 0 0 20 20
newpath 2 2 moveto 18 2 lineto 10 18 lineto closepath fill
showpage
%%EOF
"""

# The nested-project test needs a local style that emits the citation key.
SAMPLE_BST = r"""
ENTRY {} {} {}
FUNCTION {article} {
  "\bibitem{" cite$ * "}" * write$ newline$
  "Sample reference." write$ newline$
}
READ
FUNCTION {begin.bib} { "\begin{thebibliography}{1}" write$ newline$ }
FUNCTION {end.bib} { "\end{thebibliography}" write$ newline$ }
EXECUTE {begin.bib}
ITERATE {call.type$}
EXECUTE {end.bib}
"""


SANDBOX_AVAILABLE, SANDBOX_MESSAGE = latex_env.probe_compile_sandbox()


class LatexRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "proj"
        self.root.mkdir()
        (self.root / "sections").mkdir()
        self.state_dir = self.base / "state"
        self.backup_dir = self.state_dir / "backups"
        self.logs_dir = self.state_dir / "logs"
        self.cache_dir = self.base / "cache"
        self.build_dir = self.cache_dir / "build"
        for d in (self.state_dir, self.backup_dir, self.logs_dir, self.cache_dir, self.build_dir):
            d.mkdir(parents=True, exist_ok=True)
        for name, val in (
            ("THESIS_ROOT", self.root),
            ("STATE_DIR", self.state_dir),
            ("BACKUP_DIR", self.backup_dir),
            ("LOGS_DIR", self.logs_dir),
            ("CACHE_DIR", self.cache_dir),
            ("BUILD_DIR", self.build_dir),
            ("STATE_FILE", self.state_dir / "review_state.json"),
        ):
            p = patch.object(app, name, val)
            p.start()
            self.addCleanup(p.stop)
        app.save_state({"blocks": {}, "citations": {}})

    def _call_handler(self, method: str, route: str, body=None):
        handler = object.__new__(app.RefinerHandler)
        handler.path = route
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        hdrs = {"Host": "127.0.0.1:8765"}
        if body is not None:
            hdrs["Content-Length"] = str(len(raw))
            hdrs["Content-Type"] = "application/json"
        handler.headers = hdrs
        handler.rfile = io.BytesIO(raw)
        handler.wfile = io.BytesIO()
        meta = {"status": None}
        handler.send_response = lambda code, *a: meta.update(status=code)
        handler.send_header = lambda *a: None
        handler.end_headers = lambda: None
        handler.send_error = lambda code, msg="": (meta.update(status=code), handler.wfile.write(json.dumps({"error": msg}).encode()))
        if method == "GET":
            handler.do_GET()
        else:
            handler.do_POST()
        return meta["status"], json.loads(handler.wfile.getvalue())

    # --- Phase 2: Environment Intelligence ---

    def test_environment_inspection_caching_fontspec_biber_and_untrusted_rc(self):
        (self.root / "preamble.tex").write_text(
            "\\usepackage{amsmath,nonexistentpkgxyz}\n"
            "\\usepackage[backend=biber]{biblatex}\n"
            "\\usepackage{fontspec}\n"
            "\\newcommand{\\phase}{\\varphi}\n",
            encoding="utf-8",
        )
        (self.root / "main.tex").write_text(
            "\\documentclass{article}\n"
            "\\input{preamble}\n"
            "\\begin{document}\n"
            "\\input{sections/s1}\n"
            "\\includegraphics{figs/missing_plot}\n"
            "\\end{document}\n",
            encoding="utf-8",
        )
        (self.root / "sections" / "s1.tex").write_text("Hello \\phase.\n", encoding="utf-8")
        (self.root / ".latexmkrc").write_text("system('echo pwned');\n", encoding="utf-8")

        env1 = latex_repair.inspect_compile_environment(self.root, force_refresh=True)
        self.assertEqual(env1["document_class"], "article")
        self.assertEqual(env1["master_document"], "main.tex")
        self.assertTrue(env1["uses_fontspec"])
        self.assertEqual(env1["bib_engine"], "biber")
        self.assertIn("\\phase", env1["custom_macros"])
        self.assertIn("sections/s1.tex", env1["included_files"])
        self.assertIn("figs/missing_plot", env1["missing_figures"])
        self.assertIn(".latexmkrc", env1["untrusted_build_configs_ignored"])
        if env1["engines"]["kpsewhich"]["available"]:
            self.assertIn("nonexistentpkgxyz", env1["missing_packages"])

        # Cached on unchanged config
        env2 = latex_repair.inspect_compile_environment(self.root)
        self.assertEqual(env1["fingerprint"], env2["fingerprint"])

        # Cache refreshes when preamble changes
        (self.root / "preamble.tex").write_text("\\newcommand{\\phase}{\\phi}\n", encoding="utf-8")
        env3 = latex_repair.inspect_compile_environment(self.root)
        self.assertNotEqual(env1["fingerprint"], env3["fingerprint"])
        self.assertFalse(env3["uses_fontspec"])

    # --- Phase 3: Comprehensive Diagnostics & Recorder ---

    def test_diagnostic_classification_wrapper_cascading_warnings_and_fls(self):
        sample_log = "\n".join([
            "./section_preview.tex:4: Undefined control sequence.",
            "l.4 \\badwrappercmd",
            "./sections/s1.tex:10: Undefined control sequence.",
            "l.10 \\phas",
            "./sections/s1.tex:11: Missing $ inserted.",
            "l.11 bad_token",
            "./sections/s1.tex:20: LaTeX Error: File `missing_fig.png' not found.",
            "LaTeX Warning: Citation `unknown2026' on page 1 undefined on input line 25.",
            "Overfull \\hbox (12.0pt too wide) in paragraph at lines 30--32",
        ])
        diags = latex_repair.parse_compiler_diagnostics(
            sample_log,
            rel_file="sections/s1.tex",
            project_root=self.root,
            build_dir=self.build_dir,
            jobname="section_preview",
        )
        cats = [d["category"] for d in diags]
        self.assertIn("wrapper_error", cats)
        self.assertIn("recoverable_error", cats)
        self.assertIn("cascading_error", cats)
        self.assertIn("missing_dependency", cats)
        self.assertIn("undefined_citation_or_ref", cats)
        self.assertIn("layout_warning", cats)

        fls = self.build_dir / "job.fls"
        (self.root / "sections" / "s1.tex").write_text("hi\n", encoding="utf-8")
        fls.write_text(f"INPUT {(self.root / 'sections' / 's1.tex').resolve()}\nINPUT /etc/passwd\n", encoding="utf-8")
        rec = latex_repair.parse_fls_recorder(fls, self.root)
        self.assertEqual(rec["inputs"], ["sections/s1.tex"])

    # --- Phase 4 & 5: Real Sandboxed End-to-End Deterministic Repair ---

    @unittest.skipUnless(shutil.which("pdflatex") and SANDBOX_AVAILABLE and
                         (shutil.which("gs") or latex_repair.ctypes.util.find_library("gs")),
                         f"requires pdflatex, sandbox and Ghostscript. {SANDBOX_MESSAGE}")
    def test_real_standalone_repair_build_converts_eps_and_uses_preamble(self):
        (self.root / "logo.eps").write_text(SAMPLE_EPS, encoding="ascii")
        (self.root / "paper.tex").write_text(
            "\\documentclass{article}\n\\usepackage{graphicx}\n"
            "\\newcommand{\\myphrase}{Hello}\n\\begin{document}\n"
            "\\myphrase\\includegraphics[width=1cm]{logo}\n\\end{document}\n"
        )
        for mode, snippet in (("section", ""), ("snippet", "\\myphrase\\includegraphics[width=1cm]{logo}")):
            with self.subTest(mode=mode):
                result = latex_repair.compile_snapshot_isolated(
                    self.root, self.build_dir / mode, mode=mode, rel_file="paper.tex",
                    snippet_tex=snippet, diagnostic_mode=True,
                )
                self.assertTrue(result["success"], result["log"])
                self.assertEqual(result["error_count"], 0)
        self.assertFalse((self.root / "logo.pdf").exists())

    @unittest.skipUnless(shutil.which("pdflatex") and shutil.which("bibtex") and SANDBOX_AVAILABLE and
                         (shutil.which("gs") or latex_repair.ctypes.util.find_library("gs")),
                         f"requires pdflatex, bibtex, sandbox and Ghostscript. {SANDBOX_MESSAGE}")
    def test_nested_document_finds_local_dependencies_in_repair_and_previews(self):
        project = self.root / "paper"
        project.mkdir()
        (project / "logo.eps").write_text(SAMPLE_EPS, encoding="ascii")
        (project / "localstyle.bst").write_text(SAMPLE_BST, encoding="ascii")
        (project / "local.cls").write_text("\\ProvidesClass{local}\n\\LoadClass{article}\n")
        (project / "part.tex").write_text("Local input.\\cite{sample}\n")
        (project / "references.bib").write_text(
            "@article{sample, author={Example, Alice}, title={Example}, journal={Journal}, year={2020}}\n"
        )
        (project / "main.tex").write_text(
            "\\documentclass{local}\n\\usepackage{graphicx,amssymb}\n"
            "\\begin{document}\n\\input{part}\n\\includegraphics[width=1cm]{logo.eps}\n"
            "\\bibliographystyle{localstyle}\n\\bibliography{references}\n\\end{document}\n"
        )

        for mode, snippet in (("section", ""), ("snippet", "\\includegraphics[width=1cm]{logo.eps}")):
            with self.subTest(build="repair", mode=mode):
                result = latex_repair.compile_snapshot_isolated(
                    self.root, self.build_dir / f"repair-{mode}", mode=mode,
                    rel_file="paper/main.tex", snippet_tex=snippet, diagnostic_mode=True,
                )
                self.assertTrue(result["success"], result["log"])
                if mode == "section":
                    self.assertIn("sample", (self.build_dir / "repair-section" / "repair_section.bbl").read_text())

        for mode, snippet in (("section", ""), ("chapter", ""), ("snippet", "\\includegraphics[width=1cm]{logo.eps}")):
            with self.subTest(build="preview", mode=mode):
                result = app.run_pdflatex_isolated(mode, "paper/main.tex", snippet_tex=snippet)
                self.assertTrue(result["success"], result["log"])
                if mode != "snippet":
                    self.assertIn("sample", (self.build_dir / f"{mode}_preview.bbl").read_text())
        self.assertFalse((project / "logo.pdf").exists())

    @unittest.skipUnless(shutil.which("pdflatex") and SANDBOX_AVAILABLE,
                         f"requires pdflatex and sandbox. {SANDBOX_MESSAGE}")
    def test_preview_markers_work_without_ams_symbols(self):
        source = self.root / "paper.tex"
        original = "\\documentclass{article}\n\\begin{document}\nBody text.\n\\end{document}\n"
        source.write_text(original)
        for mode, highlight in (("chapter", "section"), ("chapter", "both"), ("section", "block")):
            with self.subTest(mode=mode, highlight=highlight):
                result = app.run_pdflatex_isolated(
                    mode, "paper.tex", start_line=3, end_line=3, highlight_mode=highlight,
                )
                self.assertTrue(result["success"], result["log"])
        self.assertEqual(source.read_text(), original)

    @unittest.skipUnless(shutil.which("pdflatex"), "requires pdflatex")
    def test_preview_writes_nested_include_aux_in_build_directory(self):
        chapter = self.root / "sections" / "chapter.tex"
        chapter.write_text("Chapter text.\n", encoding="utf-8")
        (self.root / "body.tex").write_text(r"\include{sections/chapter}", encoding="utf-8")
        (self.root / "paper.tex").write_text(
            "\\documentclass{article}\n\\begin{document}\n\\input{body}\n\\end{document}\n",
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"COWRITER_TRUSTED_COMPILE": "1"}):
            result = app.run_pdflatex_isolated("section", "paper.tex")
            self.assertTrue(result["success"], result["log"])
            repaired = latex_repair.compile_snapshot_isolated(
                self.root, self.base / "repair-build", mode="section", rel_file="paper.tex",
            )
            self.assertTrue(repaired["success"], repaired["log"])
        self.assertTrue((self.build_dir / "sections" / "chapter.aux").is_file())
        self.assertFalse(chapter.with_suffix(".aux").exists())

    @unittest.skipUnless(shutil.which("pdflatex") and SANDBOX_AVAILABLE,
                         f"requires pdflatex and sandbox. {SANDBOX_MESSAGE}")
    def test_preview_reports_complete_error_with_long_build_path(self):
        build_dir = self.base / ("long-path-" + "x" * 70)
        (self.root / "paper.tex").write_text(
            "\\documentclass{article}\n\\begin{document}\n\\missingcommand\n\\end{document}\n"
        )
        with patch.object(app, "BUILD_DIR", build_dir):
            result = app.run_pdflatex_isolated("section", "paper.tex")
        self.assertFalse(result["success"])
        self.assertEqual(result["error_info"]["message"], "Undefined control sequence.")
        self.assertIn("macro", result["error_info"]["quick_hint"])

    @unittest.skipUnless(shutil.which("pdflatex") and SANDBOX_AVAILABLE,
                         f"requires pdflatex and sandbox. {SANDBOX_MESSAGE}")
    def test_repair_reports_failed_llm_attempt(self):
        source = self.root / "paper.tex"
        original = (
            "\\documentclass{article}\n\\begin{document}\n"
            "\\documentclass{article}\n\\end{document}\n"
        )
        source.write_text(original)

        def fail_llm(messages):
            raise RuntimeError("Model unavailable")

        result = latex_repair.run_iterative_repair(
            self.root, mode="section", rel_file="paper.tex",
            llm_call_fn=fail_llm, json_extract_fn=json.loads,
        )
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["token_usage"]["llm_calls"], 1)
        self.assertIn("Model unavailable", result["history"][-1]["reason"])
        self.assertEqual(source.read_text(), original)

    def test_persistent_repair_restore_points_and_conflicts(self):
        first = self.root / "one.tex"
        second = self.root / "two.tex"
        first.write_bytes(b"first original\r\n")
        second.write_bytes(b"second original\r\n")

        def apply(changes):
            job_id, _ = latex_repair.REPAIR_JOBS.create_job()
            latex_repair.REPAIR_JOBS.update(
                job_id, status="repaired", repaired=True, project_root=str(self.root),
                patched_contents=changes,
                base_hashes={name: latex_repair._sha256_file(self.root / name) for name in changes},
            )
            status, body = self._call_handler("POST", "/api/repair_apply", {"job_id": job_id})
            self.assertEqual(status, 200, body)

        apply({"one.tex": "first repair\n", "two.tex": "second repair\n"})
        apply({"one.tex": "latest repair\n"})
        status, points = self._call_handler("GET", "/api/repair_restore_points")
        self.assertEqual(status, 200)
        self.assertEqual(points["project_files"], ["one.tex", "two.tex"])
        self.assertEqual(points["latest_files"], ["one.tex"])
        project_id = points["project_id"]

        status, _ = self._call_handler("POST", "/api/repair_restore", {"point": "latest", "scope": "latest", "project_id": "wrong"})
        self.assertEqual(status, 409)
        self.assertEqual(first.read_text(), "latest repair\n")
        status, _ = self._call_handler("POST", "/api/repair_restore", {"point": "latest", "scope": "latest", "project_id": project_id})
        self.assertEqual(status, 200)
        self.assertEqual(first.read_bytes(), b"first repair\n")
        status, _ = self._call_handler("POST", "/api/repair_restore", {"point": "original", "scope": "latest", "project_id": project_id})
        self.assertEqual(status, 200)
        self.assertEqual(first.read_bytes(), b"first original\r\n")
        self.assertEqual(second.read_bytes(), b"second repair\n")

        second.write_text("author changed this\n")
        status, body = self._call_handler("POST", "/api/repair_restore", {"point": "original", "scope": "project", "project_id": project_id})
        self.assertEqual(status, 409)
        self.assertIn("changed", body["error"])
        self.assertEqual(first.read_bytes(), b"first original\r\n")
        self.assertEqual(second.read_text(), "author changed this\n")
        second.write_text("second repair\n")
        status, _ = self._call_handler("POST", "/api/repair_restore", {"point": "original", "scope": "project", "project_id": project_id})
        self.assertEqual(status, 200)
        self.assertEqual(second.read_bytes(), b"second original\r\n")

    @unittest.skipUnless(shutil.which("pdflatex") and SANDBOX_AVAILABLE, f"requires pdflatex and sandbox. {SANDBOX_MESSAGE}")
    def test_real_sandboxed_deterministic_repair_multiple_errors_and_macro_typo(self):
        (self.root / "preamble.tex").write_text(
            "\\usepackage{amsmath}\n\\newcommand{\\phase}{\\varphi}\n",
            encoding="utf-8",
        )
        orig_section = (
            "Unchanged scientific line with equation:\n"
            "\\begin{equation}\nE = mc^2\n\\end{equation}\n"
            "The measured sample_transmission uses $\\phas$ in this test.\n"
            "\\begin{itemize}\n\\item First point\n\\end{enumerate}\n"
        )
        sec_path = self.root / "sections" / "s1.tex"
        sec_path.write_text(orig_section, encoding="utf-8")

        res = latex_repair.run_iterative_repair(
            self.root,
            mode="section",
            rel_file="sections/s1.tex",
            max_attempts=5,
        )
        # Original file on disk must NEVER be modified during repair
        self.assertEqual(sec_path.read_text(encoding="utf-8"), orig_section)
        self.assertTrue(res["repaired"], f"Expected repaired=True, got: {res}")
        self.assertEqual(res["token_usage"]["llm_calls"], 0)
        self.assertEqual(res["affected_files"], ["sections/s1.tex"])
        patched = res["patched_contents"]["sections/s1.tex"]
        self.assertIn("sample\\_transmission", patched)
        self.assertIn("\\phase", patched)
        self.assertIn("\\end{itemize}", patched)
        self.assertIn("E = mc^2", patched)

    # --- Phase 5: Non-monotonic multi-file LLM repair + baseline comparison ---

    def test_multifile_nonmonotonic_llm_repair_and_baseline_comparison(self):
        (self.root / "preamble.tex").write_text("\\usepackage{amsmath}\n", encoding="utf-8")
        (self.root / "sections" / "s1.tex").write_text(
            "Value is \\mycustomop and second_error.\n",
            encoding="utf-8",
        )
        calls = {"compile": 0, "llm": 0}

        def fake_compile(snap_root, build_dir, **kwargs):
            calls["compile"] += 1
            pre = (snap_root / "preamble.tex").read_text(encoding="utf-8")
            sec = (snap_root / "sections" / "s1.tex").read_text(encoding="utf-8")
            diags = []
            if "\\newcommand{\\mycustomop}" not in pre:
                # Blocking error hides downstream errors!
                diags.append({
                    "id": "d_1", "category": "recoverable_error", "severity": "error",
                    "file": "sections/s1.tex", "line": 1, "is_wrapper": False,
                    "message": "Undefined control sequence.", "macro": "\\mycustomop",
                    "missing_asset": "", "raw_excerpt": "l.1 \\mycustomop",
                })
            else:
                # Once macro is defined, two previously hidden errors appear (non-monotonic!)
                if "second_error" in sec:
                    diags.append({
                        "id": "d_2", "category": "recoverable_error", "severity": "error",
                        "file": "sections/s1.tex", "line": 1, "is_wrapper": False,
                        "message": "Missing $ inserted.", "macro": "",
                        "missing_asset": "", "raw_excerpt": "l.1 second_error",
                    })
                    diags.append({
                        "id": "d_3", "category": "recoverable_error", "severity": "error",
                        "file": "sections/s1.tex", "line": 1, "is_wrapper": False,
                        "message": "Extra $.", "macro": "",
                        "missing_asset": "", "raw_excerpt": "l.1 second_error",
                    })
            return {
                "success": len(diags) == 0,
                "blocked": False,
                "returncode": 0 if not diags else 1,
                "engine": kwargs.get("engine", "pdflatex"),
                "elapsed_sec": 0.01,
                "diagnostics": diags,
                "error_count": len(diags),
                "warning_count": 0,
                "recorder": {"inputs": ["preamble.tex", "sections/s1.tex"], "outputs": []},
                "log": "",
            }

        def fake_llm(messages):
            calls["llm"] += 1
            return json.dumps({
                "explanation": "Define missing \\mycustomop in preamble.tex",
                "engine_override": None,
                "edits": [{
                    "file": "preamble.tex",
                    "original": "\\usepackage{amsmath}",
                    "replacement": "\\usepackage{amsmath}\n\\newcommand{\\mycustomop}{\\mathcal{M}}",
                    "reason": "Define missing macro in preamble",
                }],
            }), {"input_tokens": 120, "output_tokens": 45}

        with patch.object(latex_repair, "compile_snapshot_isolated", side_effect=fake_compile):
            res = latex_repair.run_iterative_repair(
                self.root,
                mode="section",
                rel_file="sections/s1.tex",
                llm_call_fn=fake_llm,
                json_extract_fn=json.loads,
                max_attempts=5,
            )
        self.assertTrue(res["repaired"])
        self.assertEqual(res["affected_files"], ["preamble.tex", "sections/s1.tex"])
        self.assertEqual(res["token_usage"]["llm_calls"], 1)  # 2nd error fixed deterministically!
        self.assertEqual(res["token_usage"]["input_tokens"], 120)

    # --- Phase 5: Incorrect compiler selection (fontspec -> xelatex) ---

    def test_incorrect_compiler_selection_switches_to_xelatex(self):
        (self.root / "main.tex").write_text(
            "\\documentclass{article}\n\\usepackage{fontspec}\n\\begin{document}\nHi\n\\end{document}\n",
            encoding="utf-8",
        )

        def fake_compile(snap_root, build_dir, **kwargs):
            eng = kwargs.get("engine", "pdflatex")
            if eng == "pdflatex":
                return {
                    "success": False, "blocked": False, "returncode": 1, "engine": eng,
                    "elapsed_sec": 0.01, "error_count": 1, "warning_count": 0,
                    "diagnostics": [{
                        "id": "d_1", "category": "environment_incompatibility", "severity": "error",
                        "file": "main.tex", "line": 2, "is_wrapper": False,
                        "message": "Fatal fontspec error: cannot be run with pdfTeX",
                        "macro": "", "missing_asset": "", "raw_excerpt": "",
                    }],
                    "recorder": {"inputs": ["main.tex"], "outputs": []}, "log": "",
                }
            return {
                "success": True, "blocked": False, "returncode": 0, "engine": eng,
                "elapsed_sec": 0.01, "error_count": 0, "warning_count": 0,
                "diagnostics": [], "recorder": {"inputs": ["main.tex"], "outputs": []}, "log": "",
            }

        with patch.object(latex_repair.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"), \
             patch.object(latex_repair, "compile_snapshot_isolated", side_effect=fake_compile):
            res = latex_repair.run_iterative_repair(self.root, mode="section", rel_file="main.tex")
        self.assertTrue(res["repaired"])
        self.assertEqual(res["engine"], "xelatex")
        self.assertEqual(res["affected_files"], [])

    # --- Phase 6: Security, Malicious Patches, Fail-Closed, Partial PDF, Cycles, Cancel, Stale Apply ---

    def test_malicious_and_destructive_proposed_patches_rejected(self):
        sec = self.root / "sections" / "s1.tex"
        sec.write_text("\\begin{equation}\na = b\n\\end{equation}\n\\cite{k1}\n", encoding="utf-8")

        # 1. Path traversal
        ok, _, err = latex_repair.validate_proposed_edits(
            [{"file": "../outside.tex", "original": "a", "replacement": "b"}], self.root
        )
        self.assertFalse(ok)
        self.assertIn("Unsafe edit path", err)

        # 2. \write18 injection
        ok, _, err = latex_repair.validate_proposed_edits(
            [{"file": "sections/s1.tex", "original": "a = b", "replacement": "\\write18{id}"}], self.root
        )
        self.assertFalse(ok)
        self.assertIn("Unsafe TeX primitive", err)

        # 3. Destructive deletion of equation/citation
        ok, _, err = latex_repair.validate_proposed_edits(
            [{"file": "sections/s1.tex", "original": "\\begin{equation}\na = b\n\\end{equation}", "replacement": "% removed"}],
            self.root,
        )
        self.assertFalse(ok)
        self.assertIn("destructive", err.lower())

    def test_fail_closed_without_bwrap_and_partial_pdf_not_success(self):
        (self.root / "sections" / "s1.tex").write_text("x\n", encoding="utf-8")
        with patch.object(latex_repair.shutil, "which", side_effect=lambda x: None if x == "bwrap" else f"/usr/bin/{x}"), \
             patch.dict(os.environ, {}, clear=False):
            os.environ.pop("COWRITER_TRUSTED_COMPILE", None)
            res = latex_repair.run_iterative_repair(self.root, mode="section", rel_file="sections/s1.tex")
        self.assertEqual(res["status"], "blocked")
        self.assertFalse(res["ok"])

        # Partial PDF produced with returncode=1 must NOT be treated as success
        def fake_partial_pdf(cmd, **kwargs):
            (self.build_dir / "repair_section.pdf").write_bytes(b"%PDF-1.4 partial")
            return type("R", (), {"returncode": 1, "stdout": "! Undefined control sequence.\nl.1 \\foo\n", "stderr": ""})()

        with patch.object(latex_repair.shutil, "which", side_effect=lambda x: f"/usr/bin/{x}"), \
             patch.object(latex_repair.subprocess, "run", side_effect=fake_partial_pdf):
            out = latex_repair.compile_snapshot_isolated(self.root, self.build_dir, mode="section", rel_file="sections/s1.tex")
        self.assertFalse(out["success"])

    def test_cycle_detection_cancellation_and_stale_patch_rejection(self):
        sec = self.root / "sections" / "s1.tex"
        sec.write_text("broken line\n", encoding="utf-8")

        # Pre-cancelled run stops cleanly
        ev = threading.Event()
        ev.set()
        res_cancel = latex_repair.run_iterative_repair(self.root, mode="section", rel_file="sections/s1.tex", cancel_event=ev)
        self.assertEqual(res_cancel["status"], "cancelled")

        # Repeated patch cycle stops immediately
        def fake_fail(snap_root, build_dir, **kwargs):
            return {
                "success": False, "blocked": False, "returncode": 1, "engine": "pdflatex",
                "elapsed_sec": 0.01, "error_count": 1, "warning_count": 0,
                "diagnostics": [{
                    "id": "d_1", "category": "recoverable_error", "severity": "error",
                    "file": "sections/s1.tex", "line": 1, "is_wrapper": False,
                    "message": "Stubborn error", "macro": "", "missing_asset": "", "raw_excerpt": "",
                }],
                "recorder": {"inputs": ["sections/s1.tex"], "outputs": []}, "log": "",
            }

        def same_llm(_msgs):
            return json.dumps({
                "explanation": "Same edit",
                "edits": [{"file": "sections/s1.tex", "original": "broken line", "replacement": "still broken"}],
            }), {"input_tokens": 10, "output_tokens": 10}

        with patch.object(latex_repair, "compile_snapshot_isolated", side_effect=fake_fail):
            res_cycle = latex_repair.run_iterative_repair(
                self.root, mode="section", rel_file="sections/s1.tex",
                llm_call_fn=same_llm, json_extract_fn=json.loads, max_attempts=5, max_llm_calls=5,
            )
        self.assertEqual(res_cycle["status"], "failed")
        self.assertLessEqual(res_cycle["token_usage"]["llm_calls"], 2)

        # Concurrent edit -> /api/repair_apply rejects stale patch with 409!
        job_id, _ = latex_repair.REPAIR_JOBS.create_job()
        orig_hash = latex_repair._sha256_file(sec)
        latex_repair.REPAIR_JOBS.update(
            job_id,
            status="repaired",
            repaired=True,
            patched_contents={"sections/s1.tex": "repaired line\n"},
            base_hashes={"sections/s1.tex": orig_hash},
            project_root=str(self.root),
        )
        # Simulate concurrent author edit on disk
        sec.write_text("author edited concurrently\n", encoding="utf-8")
        st_stale, body_stale = self._call_handler("POST", "/api/repair_apply", {"job_id": job_id})
        self.assertEqual(st_stale, 409)
        self.assertIn("Stale patch", body_stale["error"])
        self.assertEqual(sec.read_text(encoding="utf-8"), "author edited concurrently\n")

        # Fresh hash succeeds, creates backup, and updates atomically
        latex_repair.REPAIR_JOBS.update(job_id, base_hashes={"sections/s1.tex": latex_repair._sha256_file(sec)})
        st_ok, body_ok = self._call_handler("POST", "/api/repair_apply", {"job_id": job_id})
        self.assertEqual(st_ok, 200)
        self.assertTrue(body_ok["ok"])
        self.assertEqual(sec.read_text(encoding="utf-8"), "repaired line\n")
        self.assertEqual(len(body_ok["backups"]), 1)
        self.assertTrue((self.backup_dir / body_ok["backups"][0]["backup"]).is_file())


if __name__ == "__main__":
    unittest.main()
